"""Observation parser for Slanky policy.

Converts raw observation tokens into StateSnapshot and visible entities.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from cogas_agents.policy.scripted_agent.utils import (
    add_inventory_token,
    split_power_suffix,
)

from .context import StateSnapshot
from .entity_map import Entity

if TYPE_CHECKING:
    from mettagrid.policy.policy_env_interface import PolicyEnvInterface
    from mettagrid.simulator.interface import AgentObservation, ObservationToken


def _is_global_token(tok: ObservationToken) -> bool:
    """Check if token is a global observation (not tied to grid position)."""
    return tok.is_global


class ObsParser:
    """Parses observation tokens into state snapshot and visible entities."""

    _MOVE_DELTAS: dict[str, tuple[int, int]] = {
        "move_north": (-1, 0),
        "move_south": (1, 0),
        "move_west": (0, -1),
        "move_east": (0, 1),
    }

    def __init__(self, policy_env_info: PolicyEnvInterface) -> None:
        self._obs_hr = policy_env_info.obs_height // 2
        self._obs_wr = policy_env_info.obs_width // 2
        self._tag_names = policy_env_info.tag_id_to_name
        self._action_names = policy_env_info.action_names
        self._action_by_id = {idx: name for idx, name in enumerate(self._action_names)}

        # Keep a relative position estimate per agent instance; allows recovery
        # when local-position tokens are missing.
        self._last_position: tuple[int, int] | None = None

        # Derive vibe names from full action space (primary + vibe)
        self._vibe_names: list[str] = []
        for action_name in policy_env_info.action_names:
            if action_name.startswith("change_vibe_"):
                self._vibe_names.append(action_name[len("change_vibe_") :])

        # Team IDs in observations are assigned alphabetically by the game
        # engine: clips=0, cogs=1. These are NOT tag indices — they are the actual
        # team_id values encoded in observation tokens.
        # We infer team alignment at runtime from observed tags; team_id ordering has
        # drifted in recent `metta` updates, so this is treated as a fallback only.
        self._team_id_to_alignment: dict[int, str] = {}

        # Tag-id lookup for alignment detection
        self._cogs_tag_ids: set[int] = set()
        self._clips_tag_ids: set[int] = set()
        for tag_id, tag_name in self._tag_names.items():
            if tag_name in ("team:cogs", "net:cogs"):
                self._cogs_tag_ids.add(tag_id)
            elif tag_name in ("team:clips", "net:clips"):
                self._clips_tag_ids.add(tag_id)

    def compute_wall_fingerprint(self, obs: AgentObservation) -> tuple[int, bool]:
        """Compute a hash fingerprint using ONLY wall/static entity positions.

        Uses tag tokens at obs-relative positions to identify walls and static
        structures (extractors, stations).  These don't move between ticks, so
        if the fingerprint changes the agent must have moved.  If it's identical,
        the agent stayed in place (move failed).

        Returns:
            (fingerprint_hash, has_static_entities) — the second element is True
            if at least one static entity was found in the observation.  When
            False, the fingerprint is unreliable (empty) and callers should
            fall back to optimistic movement.
        """
        center_r, center_c = self._obs_hr, self._obs_wr
        # Collect tag IDs at each obs-relative position
        cell_tags: dict[tuple[int, int], list[int]] = {}
        for tok in obs.tokens:
            if _is_global_token(tok):
                continue
            obs_r, obs_c = tok.row(), tok.col()
            if obs_r is None or obs_c is None:
                continue
            if obs_r == center_r and obs_c == center_c:
                continue
            if tok.feature.name == "tag":
                key = (obs_r, obs_c)
                if key not in cell_tags:
                    cell_tags[key] = []
                cell_tags[key].append(tok.value)

        # Build fingerprint from sorted (pos, tag_list) pairs
        # Only include static entities (walls, structures, extractors)
        parts: list[tuple[int, int, tuple[int, ...]]] = []
        for pos, tags in sorted(cell_tags.items()):
            # Resolve tag names to filter out agents (mobile entities)
            resolved = [self._tag_names.get(tid, "") for tid in tags]
            has_static = any(
                t.startswith("type:")
                and "agent" not in t
                or t == "wall"
                or "extractor" in t
                or t in ("assembler", "chest", "charger", "junction")
                for t in resolved
            )
            if has_static:
                parts.append((pos[0], pos[1], tuple(sorted(tags))))

        has_any_static = len(parts) > 0
        return hash(tuple(parts)), has_any_static

    def parse(
        self,
        obs: AgentObservation,
        step: int,
        spawn_pos: tuple[int, int],
    ) -> tuple[StateSnapshot, dict[tuple[int, int], Entity], int | None]:
        """Parse observation into state snapshot and visible entities.

        Args:
            obs: Raw observation
            step: Current tick
            spawn_pos: Agent's spawn position for offset calculation

        Returns:
            (state_snapshot, visible_entities_dict, self_team_id)
        """
        state = StateSnapshot()

        # Read center cell for inventory/vibe and position signals, and global tokens
        # for hub inventory and team metadata.
        inv: dict[str, int] = {}
        vibe_id = 0
        self_team_id: int | None = None
        last_action_name: str | None = None
        last_action_moved = False
        # Local position tokens: lp:* may appear as global or center-cell observations.
        lp_col_offset = 0  # east is positive, west is negative
        lp_row_offset = 0  # south is positive, north is negative
        has_position = False

        center_r, center_c = self._obs_hr, self._obs_wr

        for tok in obs.tokens:
            feature_name = tok.feature.name
            token_value_base = max(int(tok.feature.normalization), 1)

            # Global tokens include hub inventory, local position and team metadata.
            if _is_global_token(tok):
                if feature_name == "last_action":
                    last_action_name = self._action_by_id.get(int(tok.value))
                elif feature_name == "last_action_move":
                    last_action_moved = bool(tok.value)

                if feature_name == "lp:east":
                    lp_col_offset = tok.value
                    has_position = True
                elif feature_name == "lp:west":
                    lp_col_offset = -tok.value
                    has_position = True
                elif feature_name == "lp:south":
                    lp_row_offset = tok.value
                    has_position = True
                elif feature_name == "lp:north":
                    lp_row_offset = -tok.value
                    has_position = True
                elif feature_name == "agent:group":
                    self_team_id = tok.value
                elif feature_name.startswith("inv:"):
                    add_inventory_token(
                        inv, feature_name, tok.value, token_value_base=token_value_base
                    )
                elif feature_name.startswith("team:"):
                    resource_name = feature_name[5:]
                    base_name, power = split_power_suffix(resource_name)
                    key = f"team:{base_name}"
                    current = inv.get(key, 0)
                    inv[key] = current + tok.value * (token_value_base**power)
                continue
            else:
                # Center-cell tokens can also provide local position and self-observation.
                if tok.row() == center_r and tok.col() == center_c:
                    if feature_name == "lp:east":
                        lp_col_offset = tok.value
                        has_position = True
                    elif feature_name == "lp:west":
                        lp_col_offset = -tok.value
                        has_position = True
                    elif feature_name == "lp:south":
                        lp_row_offset = tok.value
                        has_position = True
                    elif feature_name == "lp:north":
                        lp_row_offset = -tok.value
                        has_position = True
                    elif feature_name == "agent:group":
                        self_team_id = tok.value
                    elif feature_name.startswith("inv:"):
                        add_inventory_token(
                            inv,
                            feature_name,
                            tok.value,
                            token_value_base=token_value_base,
                        )
                    elif feature_name == "vibe":
                        vibe_id = tok.value
                continue

        # Build state - lp: tokens give offset from spawn
        if has_position:
            state.position = (
                spawn_pos[0] + lp_row_offset,
                spawn_pos[1] + lp_col_offset,
            )
        elif self._last_position is not None:
            state.position = self._last_position
            if last_action_moved and last_action_name is not None:
                delta = self._MOVE_DELTAS.get(last_action_name)
                if delta is not None:
                    state.position = (
                        state.position[0] + delta[0],
                        state.position[1] + delta[1],
                    )
        else:
            state.position = spawn_pos

        self._last_position = state.position

        state.hp = inv.get("hp", 100)
        state.energy = inv.get("energy", 100)
        state.carbon = inv.get("carbon", 0)
        state.oxygen = inv.get("oxygen", 0)
        state.germanium = inv.get("germanium", 0)
        state.silicon = inv.get("silicon", 0)
        state.heart = inv.get("heart", 0)
        state.influence = inv.get("influence", 0)
        # Forward inventory schema names only (no legacy aliases).
        state.miner_gear = inv.get("miner", 0) > 0
        state.scout_gear = inv.get("scout", 0) > 0
        state.aligner_gear = inv.get("aligner", 0) > 0
        state.scrambler_gear = inv.get("scrambler", 0) > 0
        state.vibe = self._get_vibe_name(vibe_id)

        # Read team inventory from the inv dict.
        # Team tokens appear as "team:<resource>" global observation tokens,
        # parsed above into keys like "team:carbon", "team:oxygen", etc.
        state.team_carbon = inv.get("team:carbon", 0)
        state.team_oxygen = inv.get("team:oxygen", 0)
        state.team_germanium = inv.get("team:germanium", 0)
        state.team_silicon = inv.get("team:silicon", 0)
        state.team_heart = inv.get("team:heart", 0)
        state.team_influence = inv.get("team:influence", 0)

        # Parse visible entities
        visible_entities: dict[tuple[int, int], Entity] = {}
        position_features: dict[tuple[int, int], dict] = {}

        for tok in obs.tokens:
            # Skip global tokens (already processed above for local position)
            if _is_global_token(tok):
                continue

            obs_r, obs_c = tok.row(), tok.col()
            # Skip tokens without valid spatial location (shouldn't happen after is_global check)
            if obs_r is None or obs_c is None:
                continue
            # Skip center cell
            if obs_r == center_r and obs_c == center_c:
                continue

            world_r = obs_r - self._obs_hr + state.position[0]
            world_c = obs_c - self._obs_wr + state.position[1]
            world_pos = (world_r, world_c)

            if world_pos not in position_features:
                position_features[world_pos] = {"tags": [], "props": {}}

            feature_name = tok.feature.name
            if feature_name == "tag":
                position_features[world_pos]["tags"].append(tok.value)
            elif feature_name in (
                "cooldown_remaining",
                "clipped",
                "remaining_uses",
                "agent:group",
            ):
                position_features[world_pos]["props"][feature_name] = tok.value
            elif feature_name.startswith("inv:"):
                inv_dict = position_features[world_pos].setdefault("inventory", {})
                token_value_base = max(int(tok.feature.normalization), 1)
                add_inventory_token(
                    inv_dict, feature_name, tok.value, token_value_base=token_value_base
                )

        # Convert to entities
        for world_pos, features in position_features.items():
            tags = features.get("tags", [])
            if not tags:
                continue

            obj_name = self._resolve_object_name(tags)
            if obj_name == "unknown":
                continue

            props = dict(features.get("props", {}))
            inv_data = features.get("inventory")

            # Alignment from team ID
            team_id = props.pop("agent:group", None)
            if team_id is not None:
                props["team_id"] = team_id
            alignment = self._derive_alignment(
                obj_name, props.get("clipped", 0), team_id, tags
            )
            if team_id is not None and alignment in {"cogs", "clips"}:
                self._team_id_to_alignment[int(team_id)] = alignment
            if alignment:
                props["alignment"] = alignment

            # Remaining uses
            if "remaining_uses" not in props:
                props["remaining_uses"] = 999

            # Inventory amount for extractors
            if inv_data:
                props["inventory_amount"] = sum(inv_data.values())
                props["has_inventory"] = True
            else:
                props.setdefault("inventory_amount", -1)

            visible_entities[world_pos] = Entity(
                type=obj_name,
                properties=props,
                last_seen=step,
            )

        return state, visible_entities, self_team_id

    def _resolve_object_name(self, tag_ids: list[int]) -> str:
        """Resolve tag IDs to an object name."""
        resolved = [self._tag_names.get(tid, "") for tid in tag_ids]

        # Priority: type:* tags
        for tag in resolved:
            if tag.startswith("type:"):
                return tag[5:]

        # Non-team tags
        for tag in resolved:
            if tag and not tag.startswith("team:"):
                return tag

        return "unknown"

    def _get_vibe_name(self, vibe_id: int) -> str:
        if 0 <= vibe_id < len(self._vibe_names):
            return self._vibe_names[vibe_id]
        return "default"

    def _derive_alignment(
        self,
        obj_name: str,
        clipped: int,
        team_id: int | None,
        raw_tags: list[int] | None = None,
    ) -> str | None:
        if team_id is not None and team_id in self._team_id_to_alignment:
            return self._team_id_to_alignment[team_id]
        # Tag-based detection (mettagrid 0.12+ with team:/net: tags)
        if raw_tags:
            for tid in raw_tags:
                if tid in self._cogs_tag_ids:
                    return "cogs"
                if tid in self._clips_tag_ids:
                    return "clips"
        # Territory influence should not imply ownership for neutral junctions.
        if "junction" in obj_name:
            return None
        if "c:" in obj_name:
            return "cogs"
        if "clips" in obj_name or clipped > 0:
            return "clips"
        return None

    def team_alignment(self, team_id: int | None) -> str | None:
        if team_id is None:
            return None
        return self._team_id_to_alignment.get(team_id)

    @property
    def obs_half_height(self) -> int:
        return self._obs_hr

    @property
    def obs_half_width(self) -> int:
        return self._obs_wr
