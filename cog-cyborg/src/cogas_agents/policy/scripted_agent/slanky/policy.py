"""
Slanky policy — goal-tree scripted agent.

SlankyBrain coordinates per-agent state and goal evaluation.
SlankyPolicy is the multi-agent wrapper with URI-based role distribution.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from mettagrid.mettagrid_c import dtype_actions
from mettagrid.policy.policy import (
    MultiAgentPolicy,
    StatefulAgentPolicy,
    StatefulPolicyImpl,
)
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, ObservationToken
from mettagrid.simulator.interface import AgentObservation

from .context import SlankyContext, StateSnapshot
from .entity_map import Entity, EntityMap
from .goal import Goal, evaluate_goals
from .goals.aligner import AlignJunctionGoal, GetAlignerGearGoal
from .goals.miner import (
    DepositCargoGoal,
    ExploreHubGoal,
    GetMinerGearGoal,
    MineResourceGoal,
    PickResourceGoal,
)
from .goals.scout import ExploreGoal, GetScoutGearGoal
from .goals.scrambler import GetScramblerGearGoal, ScrambleJunctionGoal
from .goals.shared import EmergencyMineGoal, FallbackMineGoal, GetHeartsGoal
from .goals.stem import SelectRoleGoal
from .goals.survive import SurviveGoal
from .navigator import Navigator
from .obs_parser import ObsParser
from .trace import TraceLog


# Role vibes that map to roles — in mettagrid 0.16.5 these vibe names don't exist
# in the action space.  We keep the set for role identification but the agent's
# "resting" vibe is always "default" (needed for chest deposits).
VIBE_TO_ROLE = {"miner", "scout", "aligner", "scrambler"}

# Default fallback origin used when local-position deltas are unavailable.
# Actual maps now use relative dead-reckoning to avoid map-size coupling.
SPAWN_POS = (0, 0)

# Direction deltas for move actions
_MOVE_DELTAS = {
    "move_north": (-1, 0),
    "move_south": (1, 0),
    "move_east": (0, 1),
    "move_west": (0, -1),
}
_ROLE_TRANSIENT_BLACKBOARD_KEYS = {
    "aligner": (
        "_align_nav_steps",
        "_align_nav_target",
        "_align_cache_step",
        "_align_cached_result",
    ),
    "scrambler": (
        "_scramble_nav_steps",
        "_scramble_nav_target",
    ),
}


def _move_target(pos: tuple[int, int], action: str) -> tuple[int, int] | None:
    """Return the cell an agent tried to move to, or None if action is not a move."""
    delta = _MOVE_DELTAS.get(action)
    if delta is None:
        return None
    return (pos[0] + delta[0], pos[1] + delta[1])


def _infer_alignment_from_nearest_structure(
    position: tuple[int, int], entity_map: EntityMap
) -> str | None:
    """Infer team alignment from the nearest aligned home structure."""
    best: tuple[int, str] | None = None
    for structure_type in ("hub", "miner", "aligner", "scout", "scrambler"):
        for structure_pos, entity in entity_map.find(type_contains=structure_type):
            alignment = entity.properties.get("alignment")
            if alignment not in {"cogs", "clips"}:
                continue
            distance = abs(structure_pos[0] - position[0]) + abs(
                structure_pos[1] - position[1]
            )
            if best is None or distance < best[0]:
                best = (distance, str(alignment))
    return None if best is None else best[1]


def _clear_role_transition_state(
    agent_state: "SlankyAgentState",
    *,
    old_role: str,
    shared: dict[str, Any],
) -> None:
    """Drop stale role-specific state when a rewrite moves the agent elsewhere."""
    agent_state.navigator._cached_path = None
    agent_state.navigator._cached_target = None
    agent_state.blackboard.pop("_active_goal", None)
    for key in _ROLE_TRANSIENT_BLACKBOARD_KEYS.get(old_role, ()):
        agent_state.blackboard.pop(key, None)
    if old_role != "aligner":
        return
    claimed = shared.get("_claimed_junctions")
    if not isinstance(claimed, dict):
        return
    stale_claims = [
        junction
        for junction, claim in claimed.items()
        if isinstance(claim, tuple) and claim and claim[0] == agent_state.agent_id
    ]
    for junction in stale_claims:
        claimed.pop(junction, None)


def _make_goal_list(
    role: str,
    aggressive_hp: bool = False,
    deposit_pct: int = 100,
    aligner_frontier_late_step: int = 5000,
    aligner_frontier_distance_weight_late: float = 2.5,
) -> list[Goal]:
    """Create goal list for a role.

    Args:
        role: The agent role (miner, scout, aligner, scrambler, stem)
        aggressive_hp: If True, use more aggressive (lower) HP thresholds
        deposit_pct: Deposit cargo at this % of capacity (100=full, 50=half)
    """
    # HP thresholds: normal vs aggressive
    # Moderate thresholds + frontier targeting. Agents mostly stay near safe zones
    # via targeting, but retreat at reasonable HP levels as backup.
    # v108 had hp_aligner=30/40 with 6.88 deaths vs v107 10/15 with 37+ deaths.
    hp_miner = 20 if aggressive_hp else 25
    hp_aligner = 30 if aggressive_hp else 40
    hp_scout = 30 if aggressive_hp else 50
    hp_scrambler = 30 if aggressive_hp else 40
    hp_stem = 20 if aggressive_hp else 25

    if role == "miner":
        return [
            SurviveGoal(hp_threshold=hp_miner),
            EmergencyMineGoal(),
            GetMinerGearGoal(),
            ExploreHubGoal(),
            PickResourceGoal(),
            DepositCargoGoal(deposit_pct=deposit_pct),
            MineResourceGoal(),
            ExploreGoal(),  # Anti-noop fallback
        ]
    elif role == "scout":
        return [
            SurviveGoal(hp_threshold=hp_scout),
            EmergencyMineGoal(),
            GetScoutGearGoal(),
            ExploreGoal(),
        ]
    elif role == "aligner":
        # Aligners NEED gear + heart to align junctions.
        # NO EmergencyMine — aligners rush for gear immediately at game start.
        # Pre-positioning at station saves 50-80 steps vs mining at 1x then walking.
        # Gear before hearts: get gear first (uses starting resources), then hearts.
        # Hub has 5 free initial hearts — early_free_until=100 bypasses afford
        # check so agents grab free hearts even if gear costs depleted resources.
        # max_safe_distance=30: forces retreat if >30 cells from safe zone.
        # This prevents death marches — agents die walking 40+ cells to safety.
        # Miners don't get this cap because they need to reach distant extractors.
        return [
            SurviveGoal(hp_threshold=hp_aligner, max_safe_distance=30),
            GetAlignerGearGoal(min_step=25),
            GetHeartsGoal(
                min_hearts=5,
                early_free_until=100,
                late_min_hearts=3,
                late_min_hearts_from=5000,
            ),
            AlignJunctionGoal(
                frontier_late_step=aligner_frontier_late_step,
                frontier_distance_weight_late=aligner_frontier_distance_weight_late,
            ),
            ExploreHubGoal(),
            PickResourceGoal(),
            DepositCargoGoal(deposit_pct=deposit_pct),
            MineResourceGoal(),
            ExploreGoal(),
        ]
    elif role == "mining_aligner":
        # Mining-first aligner: gets MINER gear (10x extraction) first,
        # then adds aligner gear for junction capture. Keeps BOTH gears —
        # agent mines at 10x AND captures junctions.
        # min_hearts=2: batch 2 hearts per trip (balance speed vs efficiency).
        # Early free hearts from hub give fast first capture.
        return [
            SurviveGoal(hp_threshold=hp_aligner),
            GetMinerGearGoal(max_step=100),  # Phase 1: mine at 10x speed
            GetAlignerGearGoal(
                min_step=100
            ),  # Phase 2: add aligner gear (keeps miner gear)
            EmergencyMineGoal(),  # Emergency: mine if resources critically low (10x speed!)
            GetHeartsGoal(min_hearts=2, early_free_until=100),
            AlignJunctionGoal(
                frontier_late_step=aligner_frontier_late_step,
                frontier_distance_weight_late=aligner_frontier_distance_weight_late,
            ),
            ExploreHubGoal(),
            PickResourceGoal(),
            DepositCargoGoal(deposit_pct=deposit_pct),
            MineResourceGoal(),
            ExploreGoal(),
        ]
    elif role == "scrambler":
        # Scramblers NEED gear + heart to scramble junctions.
        # Heart batching (min_hearts=3): stock up hearts before going on scramble runs.
        # Early urgency: first 500 steps, lower resource reserve and cooldown for hearts.
        return [
            SurviveGoal(hp_threshold=hp_scrambler),
            EmergencyMineGoal(),
            GetScramblerGearGoal(),
            GetHeartsGoal(min_hearts=3, early_urgency_until=500),
            ScrambleJunctionGoal(),
            FallbackMineGoal(),
            ExploreGoal(),  # Anti-noop fallback
        ]
    elif role == "generalist":
        # Dinky-inspired: ALL agents mine AND align.
        # Mine first (200 steps), then get aligner gear, then cycle:
        # mine → deposit → get heart → align → mine
        return [
            SurviveGoal(hp_threshold=hp_miner),
            EmergencyMineGoal(),
            AlignJunctionGoal(
                frontier_late_step=aligner_frontier_late_step,
                frontier_distance_weight_late=aligner_frontier_distance_weight_late,
            ),  # Has gear + heart → align NOW (highest productive priority)
            GetAlignerGearGoal(min_step=200),  # After 200 steps of mining, get gear
            GetHeartsGoal(
                min_hearts=1
            ),  # Has gear → get heart (self-gating on resources)
            ExploreHubGoal(),
            PickResourceGoal(),
            DepositCargoGoal(deposit_pct=deposit_pct),
            MineResourceGoal(),
            ExploreGoal(),
        ]
    elif role == "stem":
        return [
            SurviveGoal(hp_threshold=hp_stem),
            EmergencyMineGoal(),
            SelectRoleGoal(),
        ]
    else:
        # Default/inactive
        return []


@dataclass(frozen=True, slots=True)
class SlankyConfig:
    role_distribution: tuple[str, ...]
    aligner_conversion_schedule: dict[int, int]
    num_teams: int
    trace_enabled: bool
    trace_level: int
    trace_agent: int
    aggressive_hp: bool
    disable_role_switching: bool
    aligner_convert_min_step: int
    deposit_pct: int
    aligner_frontier_late_step: int
    aligner_frontier_distance_weight_late: float


def build_slanky_config(
    policy_env_info: PolicyEnvInterface,
    *,
    miner: int | str = -1,
    scout: int | str = 0,
    aligner: int | str = -1,
    scrambler: int | str = -1,
    mining_aligner: int | str = 0,
    stem: int | str = 0,
    trace: int | str = 0,
    trace_level: int | str = 1,
    trace_agent: int | str = -1,
    bio: int | str = 0,
    stats: int | str = 0,
    aggressive_hp: int | str = 0,
    disable_role_switching: int | str = 1,
    aligner_convert_min_step: int | str = 1000,
    scrambler_schedule: str = "",
    deposit_threshold: int | str = 0,
    aligner_frontier_late_step: int | str = 5000,
    aligner_frontier_distance_weight_late: float | str = 2.5,
) -> SlankyConfig:
    miner = int(miner)
    scout = int(scout)
    aligner = int(aligner)
    scrambler = int(scrambler)
    mining_aligner = int(mining_aligner)
    stem = int(stem)
    trace = int(trace)
    trace_level = int(trace_level)
    trace_agent = int(trace_agent)
    aggressive_hp_bool = bool(int(aggressive_hp))
    disable_role_switching_bool = bool(int(disable_role_switching))
    aligner_convert_min_step_int = int(aligner_convert_min_step)
    conversion_steps = [
        int(step) for step in scrambler_schedule.split(",") if step.strip()
    ]
    aligner_frontier_late_step_int = int(aligner_frontier_late_step)
    aligner_frontier_distance_weight_late_float = float(
        aligner_frontier_distance_weight_late
    )
    deposit_pct = int(deposit_threshold)
    num_agents = policy_env_info.num_agents
    any_explicit = (
        miner >= 0 or aligner >= 0 or scrambler >= 0 or scout > 0 or mining_aligner > 0
    )
    if stem > 0 or any_explicit:
        if miner == -1:
            miner = 0
        if aligner == -1:
            aligner = 0
        if scrambler == -1:
            scrambler = 0
    else:
        if num_agents >= 8:
            miner = num_agents // 2
            aligner = num_agents // 2
            scrambler = 0
        else:
            miner = max(1, num_agents // 2)
            aligner = num_agents - miner
            scrambler = max(0, num_agents - (miner + aligner))

    team_roles: list[str] = []
    a_total = aligner + mining_aligner
    total = miner + a_total + scrambler
    priority_positions = [1, 2, 4, 6, 3, 7, 5, 0]
    aligner_positions: set[int] = set()
    scrambler_positions: set[int] = set()
    for pos in priority_positions:
        if pos >= total:
            continue
        if len(aligner_positions) < a_total:
            aligner_positions.add(pos)
        elif len(scrambler_positions) < scrambler:
            scrambler_positions.add(pos)
    ai = 0
    for i in range(total):
        if i in aligner_positions:
            team_roles.append("mining_aligner" if ai < mining_aligner else "aligner")
            ai += 1
        elif i in scrambler_positions:
            team_roles.append("scrambler")
        else:
            team_roles.append("miner")
    scrambler = 0
    team_roles.extend(["scout"] * scout)
    team_roles.extend(["scrambler"] * scrambler)
    team_roles.extend(["stem"] * stem)

    team_size = len(team_roles) if team_roles else 1
    num_teams = max(1, (num_agents + team_size - 1) // team_size)
    role_distribution = tuple((team_roles * num_teams)[:num_agents])

    aligner_conversion_schedule: dict[int, int] = {}
    if num_agents > 6 and conversion_steps:
        aligner_ids = [
            aid for aid, role in enumerate(role_distribution) if role == "aligner"
        ]
        if len(aligner_ids) >= 3:
            for i, aid in enumerate(aligner_ids[:-1]):
                if i < len(conversion_steps):
                    aligner_conversion_schedule[aid] = conversion_steps[i]

    return SlankyConfig(
        role_distribution=role_distribution,
        aligner_conversion_schedule=aligner_conversion_schedule,
        num_teams=num_teams,
        trace_enabled=bool(trace),
        trace_level=trace_level,
        trace_agent=trace_agent,
        aggressive_hp=aggressive_hp_bool,
        disable_role_switching=disable_role_switching_bool,
        aligner_convert_min_step=aligner_convert_min_step_int,
        deposit_pct=deposit_pct if deposit_pct > 0 else 100,
        aligner_frontier_late_step=aligner_frontier_late_step_int,
        aligner_frontier_distance_weight_late=aligner_frontier_distance_weight_late_float,
    )


class SlankyAgentState:
    """Persistent state for a slanky agent across ticks."""

    def __init__(self, agent_id: int, role: str, goals: list[Goal]) -> None:
        self.agent_id = agent_id
        self.role = role
        self.goals = goals
        self.entity_map = EntityMap()
        self.navigator = Navigator()
        self.blackboard: dict[str, Any] = {}
        self.step = 0
        self.my_team_id: int | None = None
        self.my_team_alignment: str | None = None


class SlankyBrain(StatefulPolicyImpl[SlankyAgentState]):
    """Per-agent coordinator that owns state and evaluates the goal tree."""

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        agent_id: int,
        role: str,
        trace_enabled: bool = False,
        trace_level: int = 1,
        trace_agent: int = -1,
        convert_to_scrambler_at_step: int | None = None,
        aggressive_hp: bool = False,
        disable_role_switching: bool = False,
        aligner_convert_min_step: int = 1000,
        deposit_pct: int = 100,
        aligner_frontier_late_step: int = 5000,
        aligner_frontier_distance_weight_late: float = 2.5,
        shared: dict[str, Any] | None = None,
    ) -> None:
        self._agent_id = agent_id
        self._policy_env_info = policy_env_info
        self._role = role
        self._obs_parser = ObsParser(policy_env_info)
        self._action_names = policy_env_info.action_names
        self._shared = {} if shared is None else shared

        # Tracing
        self._trace_enabled = trace_enabled
        self._trace_level = trace_level
        self._trace_agent = trace_agent  # -1 = trace all

        # Role conversion: if set, this aligner becomes a scrambler at the specified step
        self._convert_to_scrambler_at_step = convert_to_scrambler_at_step

        # HP threshold mode
        self._aggressive_hp = aggressive_hp

        # Disable dynamic miner↔aligner role switching
        self._disable_role_switching = disable_role_switching

        # Minimum step before aligner→miner conversion is allowed
        self._aligner_convert_min_step = aligner_convert_min_step

        # Deposit threshold
        self._deposit_pct = deposit_pct
        self._aligner_frontier_late_step = aligner_frontier_late_step
        self._aligner_frontier_distance_weight_late = (
            aligner_frontier_distance_weight_late
        )

    def initial_agent_state(self) -> SlankyAgentState:
        goals = _make_goal_list(
            self._role,
            aggressive_hp=self._aggressive_hp,
            deposit_pct=self._deposit_pct,
            aligner_frontier_late_step=self._aligner_frontier_late_step,
            aligner_frontier_distance_weight_late=self._aligner_frontier_distance_weight_late,
        )
        state = SlankyAgentState(
            agent_id=self._agent_id,
            role=self._role,
            goals=goals,
        )
        return state

    # Movement deltas for dead-reckoning position tracking
    _MOVE_DELTAS = {
        "move_north": (-1, 0),
        "move_south": (1, 0),
        "move_west": (0, -1),
        "move_east": (0, 1),
    }

    def step_with_state(
        self, obs: AgentObservation, agent_state: SlankyAgentState
    ) -> tuple[Action, SlankyAgentState]:
        agent_state.step += 1

        state = self._parse_and_sync_world(obs, agent_state)
        self._refresh_agent_state(state, agent_state)

        vibe_reset_action = self._maybe_reset_vibe(state, agent_state)
        if vibe_reset_action is not None:
            return vibe_reset_action, agent_state

        self._maybe_apply_role_transitions(agent_state)
        trace = self._build_trace(agent_state)
        self._apply_idle_reset(agent_state, trace)
        ctx = self._build_context(state, agent_state, trace)
        action = self._select_action(state, agent_state, ctx, trace)
        self._emit_trace(state, agent_state, trace)
        self._publish_infos(agent_state, trace)
        agent_state.blackboard["_last_action"] = action.name
        return action, agent_state

    def _parse_and_sync_world(
        self, obs: AgentObservation, agent_state: SlankyAgentState
    ) -> StateSnapshot:
        state, visible_entities, self_team_id = self._obs_parser.parse(
            obs, agent_state.step, SPAWN_POS
        )
        agent_state.entity_map.update_from_observation(
            agent_pos=state.position,
            obs_half_height=self._obs_parser.obs_half_height,
            obs_half_width=self._obs_parser.obs_half_width,
            visible_entities=visible_entities,
            step=agent_state.step,
        )
        self._sync_team_identity(agent_state, state, self_team_id)
        self._sync_shared_discoveries(agent_state)
        return state

    def _sync_team_identity(
        self,
        agent_state: SlankyAgentState,
        state: StateSnapshot,
        self_team_id: int | None,
    ) -> None:
        if self_team_id is not None:
            agent_state.my_team_id = self_team_id
        elif agent_state.my_team_id is None:
            hub = agent_state.entity_map.find_nearest(
                state.position, type_contains="hub"
            )
            if hub is not None:
                _, hub_entity = hub
                cid = hub_entity.properties.get("team_id")
                if cid is not None:
                    agent_state.my_team_id = cid
        if agent_state.my_team_id is not None:
            parsed_alignment = self._obs_parser.team_alignment(agent_state.my_team_id)
            if parsed_alignment in {"cogs", "clips"}:
                agent_state.my_team_alignment = parsed_alignment
        if agent_state.my_team_alignment is None:
            inferred_alignment = _infer_alignment_from_nearest_structure(
                state.position, agent_state.entity_map
            )
            if inferred_alignment in {"cogs", "clips"}:
                agent_state.my_team_alignment = inferred_alignment

    def _sync_shared_discoveries(self, agent_state: SlankyAgentState) -> None:
        shared_junctions = self._shared.setdefault("_shared_junctions", {})
        for jpos, e in agent_state.entity_map.find(type_contains="junction"):
            alignment = e.properties.get("alignment")
            shared_junctions[jpos] = (alignment, agent_state.step)
        shared_wall_list = self._shared.setdefault("_shared_wall_list", [])
        shared_wall_set = self._shared.setdefault("_shared_wall_set", set())
        if agent_state.step % 10 == 0:
            local_walls = agent_state.entity_map._type_index.get("wall", set())
            for wpos in local_walls:
                if wpos not in shared_wall_set:
                    shared_wall_set.add(wpos)
                    shared_wall_list.append(wpos)
        sync_idx = agent_state.blackboard.get("_wall_sync_idx", 0)
        emap = agent_state.entity_map
        while sync_idx < len(shared_wall_list):
            wpos = shared_wall_list[sync_idx]
            sync_idx += 1
            if wpos not in emap.explored:
                emap.entities[wpos] = Entity(type="wall", properties={"shared": True})
                emap._type_index.setdefault("wall", set()).add(wpos)
                emap.explored.add(wpos)
        agent_state.blackboard["_wall_sync_idx"] = sync_idx

    def _refresh_agent_state(
        self, state: StateSnapshot, agent_state: SlankyAgentState
    ) -> None:
        self._detect_useful_action(state, agent_state)
        self._handle_respawn_reset(state, agent_state)
        self._update_move_failures(state, agent_state)
        agent_state.blackboard["_last_pos"] = state.position

    def _handle_respawn_reset(
        self, state: StateSnapshot, agent_state: SlankyAgentState
    ) -> None:
        last_pos = agent_state.blackboard.get("_last_pos")
        if last_pos is None:
            return
        dx = abs(state.position[0] - last_pos[0])
        dy = abs(state.position[1] - last_pos[1])
        if dx + dy <= 20:
            return
        agent_state.navigator._cached_path = None
        agent_state.navigator._cached_target = None
        agent_state.blackboard["_depositing"] = False
        agent_state.blackboard["_at_extractor"] = False
        agent_state.blackboard["_emergency_mine_active"] = False
        agent_state.blackboard["_move_fail_count"] = 0
        agent_state.blackboard.pop("_heart_hub_bumps", None)
        agent_state.blackboard.pop("_at_extractor_stall_count", None)
        agent_state.blackboard.pop("target_resource", None)
        agent_state.entity_map.clear_far_entities(state.position, radius=30)

    def _update_move_failures(
        self, state: StateSnapshot, agent_state: SlankyAgentState
    ) -> None:
        last_pos = agent_state.blackboard.get("_last_pos")
        last_action = agent_state.blackboard.get("_last_action", "")
        if (
            last_pos is None
            or not last_action.startswith("move_")
            or state.position != last_pos
        ):
            agent_state.blackboard["_move_fail_count"] = 0
            return
        fail_count = agent_state.blackboard.get("_move_fail_count", 0) + 1
        agent_state.blackboard["_move_fail_count"] = fail_count
        if fail_count >= 2:
            blocked_pos = _move_target(last_pos, last_action)
            if blocked_pos is not None:
                agent_state.entity_map.mark_failed_move(blocked_pos)
        if fail_count < 3:
            return
        agent_state.navigator._cached_path = None
        agent_state.navigator._cached_target = None
        if fail_count >= 6:
            agent_state.blackboard.pop("target_resource", None)
            agent_state.blackboard["_move_fail_count"] = 0

    def _maybe_reset_vibe(
        self, state: StateSnapshot, agent_state: SlankyAgentState
    ) -> Action | None:
        current_vibe = state.vibe
        if current_vibe != "default" and not agent_state.blackboard.get(
            "_vibe_goal_active"
        ):
            return Action(name="change_vibe_default")
        agent_state.blackboard.pop("_vibe_goal_active", None)
        return None

    def _maybe_apply_role_transitions(self, agent_state: SlankyAgentState) -> None:
        if (
            self._convert_to_scrambler_at_step is not None
            and agent_state.step == self._convert_to_scrambler_at_step
            and agent_state.role != "scrambler"
        ):
            if self._trace_enabled:
                print(
                    f"[slanky][t={agent_state.step} a={self._agent_id}] converting {agent_state.role}→scrambler"
                )
            agent_state.blackboard["change_role"] = "scrambler"
        if not self._disable_role_switching:
            pass
        if "change_role" not in agent_state.blackboard:
            return
        new_role = agent_state.blackboard.pop("change_role")
        old_role = agent_state.role
        if new_role not in VIBE_TO_ROLE:
            return
        if new_role != old_role:
            _clear_role_transition_state(
                agent_state,
                old_role=old_role,
                shared=self._shared,
            )
        agent_state.role = new_role
        agent_state.goals = _make_goal_list(
            new_role,
            aggressive_hp=self._aggressive_hp,
            deposit_pct=self._deposit_pct,
            aligner_frontier_late_step=self._aligner_frontier_late_step,
            aligner_frontier_distance_weight_late=self._aligner_frontier_distance_weight_late,
        )

    def _build_trace(self, agent_state: SlankyAgentState) -> TraceLog | None:
        if not self._should_trace(agent_state):
            return None
        trace = TraceLog()
        last_useful = agent_state.blackboard.get("_last_useful_step", 0)
        trace.steps_since_useful = agent_state.step - last_useful
        return trace

    def _apply_idle_reset(
        self, agent_state: SlankyAgentState, trace: TraceLog | None
    ) -> None:
        steps_since_useful = (
            trace.steps_since_useful
            if trace is not None
            else agent_state.step - agent_state.blackboard.get("_last_useful_step", 0)
        )
        if steps_since_useful < 40 or steps_since_useful % 20 != 0:
            return
        agent_state.navigator._cached_path = None
        agent_state.navigator._cached_target = None
        agent_state.blackboard.pop("target_resource", None)
        if trace is not None:
            trace.activate(
                "IdleReset", f"clearing cache after {steps_since_useful} idle steps"
            )

    def _build_context(
        self,
        state: StateSnapshot,
        agent_state: SlankyAgentState,
        trace: TraceLog | None,
    ) -> SlankyContext:
        return SlankyContext(
            state=state,
            role=agent_state.role,
            map=agent_state.entity_map,
            blackboard=agent_state.blackboard,
            navigator=agent_state.navigator,
            trace=trace,
            action_names=self._action_names,
            agent_id=self._agent_id,
            step=agent_state.step,
            my_team_id=agent_state.my_team_id,
            team_alignment=agent_state.my_team_alignment,
            shared=self._shared,
        )

    def _select_action(
        self,
        state: StateSnapshot,
        agent_state: SlankyAgentState,
        ctx: SlankyContext,
        trace: TraceLog | None,
    ) -> Action:
        fail_count = agent_state.blackboard.get("_move_fail_count", 0)
        if fail_count < 6:
            return evaluate_goals(agent_state.goals, ctx)
        action = agent_state.navigator.explore(
            state.position,
            agent_state.entity_map,
            direction_bias=["north", "east", "south", "west"][self._agent_id % 4],
        )
        agent_state.blackboard["_active_goal"] = f"ForceExplore(stuck={fail_count})"
        if trace:
            trace.active_goal_chain = agent_state.blackboard["_active_goal"]
            trace.action_name = action.name
        return action

    def _emit_trace(
        self,
        state: StateSnapshot,
        agent_state: SlankyAgentState,
        trace: TraceLog | None,
    ) -> None:
        if trace is None:
            return
        line = trace.format_line(
            step=agent_state.step,
            agent_id=self._agent_id,
            role=agent_state.role,
            pos=state.position,
            hp=state.hp,
            level=self._trace_level,
        )
        print(f"[slanky] {line}")
        if agent_state.step % 25 == 0 or agent_state.step == 3:
            print(
                f"[slanky][t={agent_state.step} a={self._agent_id}] "
                f"team: C={state.team_carbon} O={state.team_oxygen} "
                f"G={state.team_germanium} S={state.team_silicon} "
                f"cargo={state.cargo_total}/{state.cargo_capacity} "
                f"energy={state.energy}"
            )

    def _publish_infos(
        self, agent_state: SlankyAgentState, trace: TraceLog | None
    ) -> None:
        active_goal = trace.active_goal_chain if trace else ""
        nav_target = trace.nav_target if trace else None
        if trace is None:
            active_goal = agent_state.blackboard.get("_active_goal", "")
            nav_target = agent_state.navigator._cached_target
        info: dict[str, Any] = {
            "role": agent_state.role,
            "goal": active_goal,
        }
        if nav_target:
            info["target"] = f"{nav_target[0]},{nav_target[1]}"
        target_resource = agent_state.blackboard.get("target_resource")
        if target_resource:
            info["mining"] = target_resource
        self._infos = info

    def _should_trace(self, agent_state: SlankyAgentState) -> bool:
        if not self._trace_enabled:
            return False
        if self._trace_agent >= 0 and self._agent_id != self._trace_agent:
            return False
        return True

    def _detect_useful_action(
        self, state: StateSnapshot, agent_state: SlankyAgentState
    ) -> None:
        """Detect progress signals so idle recovery does not reset active work."""
        bb = agent_state.blackboard

        prev_cargo = bb.get("_prev_cargo", 0)
        prev_heart = bb.get("_prev_heart", 0)
        prev_team_total = bb.get("_prev_team_total", 0)

        current_cargo = state.cargo_total
        current_heart = state.heart
        current_team_total = (
            state.team_carbon
            + state.team_oxygen
            + state.team_germanium
            + state.team_silicon
        )

        mined = current_cargo > prev_cargo
        deposited = current_cargo < prev_cargo and current_team_total > prev_team_total
        changed_heart = current_heart != prev_heart
        if mined or deposited or changed_heart:
            bb["_last_useful_step"] = agent_state.step

        bb["_prev_cargo"] = current_cargo
        bb["_prev_heart"] = current_heart
        bb["_prev_team_total"] = current_team_total


class SlankyAgentPolicy(StatefulAgentPolicy[SlankyAgentState]):
    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        *,
        agent_id: int,
        config: SlankyConfig,
        shared: dict[str, Any] | None = None,
    ) -> None:
        role = (
            config.role_distribution[agent_id]
            if agent_id < len(config.role_distribution)
            else "default"
        )
        self._config = config
        self._shared = {} if shared is None else shared
        self._forced_resource_bias: str | None = None
        super().__init__(
            SlankyBrain(
                policy_env_info=policy_env_info,
                agent_id=agent_id,
                role=role,
                trace_enabled=config.trace_enabled,
                trace_level=config.trace_level,
                trace_agent=config.trace_agent,
                convert_to_scrambler_at_step=config.aligner_conversion_schedule.get(
                    agent_id
                ),
                aggressive_hp=config.aggressive_hp,
                disable_role_switching=config.disable_role_switching,
                aligner_convert_min_step=config.aligner_convert_min_step,
                deposit_pct=config.deposit_pct,
                aligner_frontier_late_step=config.aligner_frontier_late_step,
                aligner_frontier_distance_weight_late=config.aligner_frontier_distance_weight_late,
                shared=self._shared,
            ),
            policy_env_info,
            agent_id=agent_id,
        )

    @property
    def agent_state(self) -> SlankyAgentState | None:
        return self._state

    def apply_strategy(
        self,
        *,
        role: str | None,
        resource_bias: str | None,
        step_index: int,
    ) -> None:
        if not self._state_initialized:
            self.reset()
        agent_state = self._state
        if agent_state is None:
            return
        blackboard = agent_state.blackboard
        if role is not None and role != agent_state.role:
            blackboard["change_role"] = role
        if resource_bias is not None:
            blackboard["target_resource"] = resource_bias
            blackboard["_target_resource_step"] = step_index
            self._forced_resource_bias = resource_bias
            return
        if (
            self._forced_resource_bias is not None
            and blackboard.get("target_resource") == self._forced_resource_bias
        ):
            blackboard.pop("target_resource", None)
            blackboard.pop("_target_resource_step", None)
        self._forced_resource_bias = None

    def reset(self, simulation=None) -> None:
        self._forced_resource_bias = None
        super().reset(simulation=simulation)


class SlankyPolicy(MultiAgentPolicy):
    """Multi-agent goal-tree policy with URI-based role distribution."""

    short_names = None

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: str = "cpu",
        miner: int | str = -1,
        scout: int | str = 0,
        aligner: int | str = -1,
        scrambler: int | str = -1,
        mining_aligner: int | str = 0,
        stem: int | str = 0,
        trace: int | str = 0,
        trace_level: int | str = 1,
        trace_agent: int | str = -1,
        bio: int | str = 0,
        stats: int | str = 0,
        aggressive_hp: int | str = 0,
        disable_role_switching: int | str = 1,
        aligner_convert_min_step: int | str = 1000,
        scrambler_schedule: str = "",
        deposit_threshold: int | str = 0,
        aligner_frontier_late_step: int | str = 5000,
        aligner_frontier_distance_weight_late: float | str = 2.5,
        **kwargs: object,
    ) -> None:
        del kwargs
        super().__init__(policy_env_info, device=device)
        self._config = build_slanky_config(
            policy_env_info,
            miner=miner,
            scout=scout,
            aligner=aligner,
            scrambler=scrambler,
            mining_aligner=mining_aligner,
            stem=stem,
            trace=trace,
            trace_level=trace_level,
            trace_agent=trace_agent,
            aggressive_hp=aggressive_hp,
            disable_role_switching=disable_role_switching,
            aligner_convert_min_step=aligner_convert_min_step,
            scrambler_schedule=scrambler_schedule,
            deposit_threshold=deposit_threshold,
            aligner_frontier_late_step=aligner_frontier_late_step,
            aligner_frontier_distance_weight_late=aligner_frontier_distance_weight_late,
        )
        self._feature_by_id = {f.id: f for f in policy_env_info.obs_features}
        self._action_name_to_index = {
            name: i for i, name in enumerate(policy_env_info.action_names)
        }
        self._noop_action_value = dtype_actions.type(
            self._action_name_to_index.get("noop", 0)
        )
        self._trace_enabled = self._config.trace_enabled
        self._agent_policies: dict[int, SlankyAgentPolicy] = {}
        self._shared: dict[str, Any] = {}
        if self._trace_enabled:
            print(
                f"[slanky] Role distribution ({self._config.num_teams} teams): {list(self._config.role_distribution)}"
            )
            for aid, step in sorted(self._config.aligner_conversion_schedule.items()):
                print(
                    f"[slanky] Aligner (agent {aid}) will convert to scrambler at step {step}"
                )

    def agent_policy(self, agent_id: int) -> SlankyAgentPolicy:
        if agent_id not in self._agent_policies:
            self._agent_policies[agent_id] = SlankyAgentPolicy(
                self._policy_env_info,
                agent_id=agent_id,
                config=self._config,
                shared=self._shared,
            )
        return self._agent_policies[agent_id]

    def step_batch(self, raw_observations: np.ndarray, raw_actions: np.ndarray) -> None:
        raw_actions[...] = self._noop_action_value
        num_agents = min(raw_observations.shape[0], self._policy_env_info.num_agents)
        for agent_id in range(num_agents):
            obs = self._raw_obs_to_agent_obs(agent_id, raw_observations[agent_id])
            action = self.agent_policy(agent_id).step(obs)
            action_index = self._action_name_to_index.get(action.name, 0)
            raw_actions[agent_id] = dtype_actions.type(action_index)

    def reset(self) -> None:
        self._agent_policies.clear()
        self._shared.clear()

    def _raw_obs_to_agent_obs(
        self, agent_id: int, raw_obs: np.ndarray
    ) -> AgentObservation:
        tokens: list[ObservationToken] = []
        for token in raw_obs:
            feature_id = int(token[1])
            if feature_id == 0xFF:
                break
            feature = self._feature_by_id.get(feature_id)
            if feature is None:
                continue
            location_packed = int(token[0])
            value = int(token[2])
            tokens.append(
                ObservationToken(
                    feature=feature,
                    value=value,
                    raw_token=(location_packed, feature_id, value),
                )
            )
        return AgentObservation(agent_id=agent_id, tokens=tokens)
