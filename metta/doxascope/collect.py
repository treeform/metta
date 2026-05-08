"""
Doxascope data collection module.

Provides DoxascopeLogger and DoxascopeEventHandler for capturing per-timestep
memory vectors, positions, and inventory from running simulations.

Ported from the doxascope branch and adapted for the current main-branch APIs.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import optree
import torch

from mettagrid.simulator.interface import SimulatorEventHandler

logger = logging.getLogger(__name__)


AGENT_STAT_KEYS = [
    # Movement
    "action.move.success",
    "action.move.failed",
    "action.noop.success",
    "action.change_vibe.success",
    "action.failed",
    # Combat
    "action.attack.success",
    "action.attack.failed",
    # Junctions
    "junction.aligned_by_agent",
    "junction.scrambled_by_agent",
    # Exploration
    "cell.unique_visited",
    "cell.max_distance_from_spawn",
    # Survival
    "death",
    "status.max_steps_without_motion",
    # Per-resource flows
    "oxygen.gained",
    "oxygen.lost",
    "carbon.gained",
    "carbon.lost",
    "germanium.gained",
    "germanium.lost",
    "silicon.gained",
    "silicon.lost",
    "hp.gained",
    "hp.lost",
    "heart.gained",
    "heart.lost",
    "energy.gained",
    "energy.lost",
]


class DoxascopeLogger:
    """Logs memory vectors and position data during simulation."""

    def __init__(
        self,
        enabled: bool,
        simulation_id: str,
        output_dir: str = "./train_dir/doxascope/raw_data/",
    ):
        self.enabled = enabled
        if not self.enabled:
            return

        self.base_dir = Path(output_dir)
        self.simulation_id = simulation_id
        self.data: List[Dict] = []
        self.timestep = 0
        self.agent_id_map: Optional[Dict[int, int]] = None
        self.agent_type_id: int = 0
        self.output_file: Optional[Path] = None
        self.resource_names: Optional[List[str]] = None
        self.component_metadata: Optional[List[Dict[str, Any]]] = None
        self.object_type_names: List[str] = []
        self.output_dir: Optional[Path] = None

    def clone(self, simulation_id: str) -> "DoxascopeLogger":
        """Create a fresh logger instance with the same configuration but new simulation ID."""
        new_logger = DoxascopeLogger(
            enabled=self.enabled,
            simulation_id=simulation_id,
            output_dir=str(self.base_dir),
        )
        if self.output_dir is not None:
            new_logger.output_dir = self.output_dir
            new_logger.output_file = new_logger.output_dir / f"doxascope_data_{simulation_id}.json"
        if self.object_type_names:
            new_logger.object_type_names = self.object_type_names
        if self.resource_names is not None:
            new_logger.resource_names = self.resource_names
        if self.component_metadata is not None:
            new_logger.component_metadata = self.component_metadata
        return new_logger

    def configure(
        self,
        policy_uri: str,
        object_type_names: Optional[List[str]] = None,
        resource_names: Optional[List[str]] = None,
    ):
        """Configure the logger with policy-specific information."""
        if not self.enabled:
            return

        self.resource_names = resource_names

        # Strip URI scheme to get the policy path
        clean_uri = policy_uri
        for prefix in ("file://", "s3://", "metta://policy/", "metta://"):
            if clean_uri.startswith(prefix):
                clean_uri = clean_uri[len(prefix) :]
                break

        # Split name:version only on the path portion (after scheme removal)
        stem = Path(clean_uri).stem
        if ":" in stem:
            base_name = stem.split(":", 1)[0]
            version = stem.split(":", 1)[1]
        else:
            # Use the last path component as the base name
            base_name = stem if stem else Path(clean_uri).name or "unknown_policy"
            version = None

        if version:
            self.output_dir = self.base_dir / base_name / version
        else:
            self.output_dir = self.base_dir / base_name

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.output_file = self.output_dir / f"doxascope_data_{self.simulation_id}.json"

    def _build_agent_id_map(self, env_grid_objects: Dict) -> Dict[int, int]:
        """Build mapping from agent IDs to grid object IDs."""
        agent_id_map: Dict[int, int] = {}
        for obj_id, obj in env_grid_objects.items():
            agent_id = obj.get("agent_id")
            if agent_id is not None:
                agent_id_map[agent_id] = obj_id
        return agent_id_map

    def log_timestep(
        self,
        policies: list,
        env_grid_objects: Dict,
        object_type_names: Optional[List[str]] = None,
        agent_stats: Optional[Dict[int, Dict[str, float]]] = None,
    ):
        """Log memory vectors, positions, and per-agent stats for all agents at current timestep."""
        if not self.enabled:
            return

        self.timestep += 1

        if self.timestep == 1:
            self.object_type_names = object_type_names or []

        if not policies:
            return

        agent_map = self._build_agent_id_map(env_grid_objects)
        timestep_data: Dict[str, Any] = {"timestep": self.timestep, "agents": []}

        seen_policy_types = set()

        for agent_idx, agent_policy in enumerate(policies):
            if agent_policy is None:
                continue

            agent_id = agent_idx
            if agent_id not in agent_map:
                if self.timestep == 1:
                    logger.warning(
                        "Agent ID %d not found in agent_map (available: %s)",
                        agent_id,
                        list(agent_map.keys()),
                    )
                continue

            # Extract the underlying policy
            underlying_policy = None
            if hasattr(agent_policy, "_policy"):
                underlying_policy = agent_policy._policy
            elif hasattr(agent_policy, "_base_policy"):
                base = agent_policy._base_policy
                if hasattr(base, "_policy"):
                    underlying_policy = base._policy
                else:
                    underlying_policy = base
            elif hasattr(agent_policy, "_parent"):
                underlying_policy = agent_policy._parent

            if underlying_policy is None:
                policy_type = type(agent_policy)
                if self.timestep == 1 and policy_type not in seen_policy_types:
                    logger.warning(
                        "Could not extract underlying policy from agent %d (type %s)",
                        agent_id,
                        policy_type,
                    )
                    seen_policy_types.add(policy_type)
                continue

            # Find CortexTD component
            cortex_component = self._find_cortex_component(underlying_policy)
            if cortex_component is None:
                policy_type = type(underlying_policy)
                if self.timestep == 1 and policy_type not in seen_policy_types:
                    logger.info(
                        "No CortexTD component in policy for agent %d (type: %s) - skipping",
                        agent_id,
                        policy_type.__name__,
                    )
                    seen_policy_types.add(policy_type)
                continue

            # Enable stack output caching on first encounter
            if cortex_component._last_stack_output is None:
                cortex_component._last_stack_output = {}

            # Extract memory vector
            memory_vector = self._extract_memory(cortex_component, agent_id)

            if memory_vector is None:
                if self.timestep == 1:
                    logger.warning(
                        "Failed to extract memory for agent %d (state may not be initialized yet)",
                        agent_id,
                    )
                continue

            # Extract stack output (CortexTD output y that feeds into action head)
            stack_output = self._extract_stack_output(cortex_component, agent_id)

            # Get position from grid objects
            grid_obj_id = agent_map[agent_id]
            grid_obj = env_grid_objects[grid_obj_id]
            position = (grid_obj["r"], grid_obj["c"])

            # Get inventory
            inventory_raw = grid_obj.get("inventory", {})
            if inventory_raw and self.resource_names:
                inventory = {
                    self.resource_names[int(resource_id)]: int(quantity)
                    for resource_id, quantity in inventory_raw.items()
                    if 0 <= int(resource_id) < len(self.resource_names)
                }
            elif inventory_raw:
                inventory = {str(k): int(v) for k, v in inventory_raw.items()}
            else:
                inventory = {}

            record = {
                "agent_id": agent_id,
                "memory_vector": memory_vector.detach().cpu().numpy().astype(np.float32).tolist(),
                "position": position,
                "inventory": inventory,
                "policy_type": type(underlying_policy).__name__,
            }
            if stack_output is not None:
                record["stack_output"] = stack_output.detach().cpu().numpy().astype(np.float32).tolist()
            if agent_stats and agent_id in agent_stats:
                record["stats"] = agent_stats[agent_id]
            timestep_data["agents"].append(record)

        if timestep_data["agents"]:
            self.data.append(timestep_data)
        elif self.timestep == 1:
            logger.warning("Doxascope: No agent data collected at timestep %d", self.timestep)

    def _find_cortex_component(self, policy: Any) -> Optional[Any]:
        """Find CortexTD component in a policy's component list."""
        if not hasattr(policy, "components"):
            return None
        for comp in policy.components.values():
            if comp.__class__.__name__ in ("CortexTD", "CortexStack"):
                return comp
        return None

    def _extract_memory(self, cortex_component: Any, agent_id: int) -> Optional[torch.Tensor]:
        """Extract memory vector for a specific agent from cortex state."""
        rollout_state = cortex_component._rollout_current_state
        rollout_env_ids = getattr(cortex_component, "_rollout_current_agent_slot_ids", None)
        if rollout_env_ids is None:
            rollout_env_ids = getattr(cortex_component, "_rollout_current_env_ids", None)

        memory_vector = None

        # Try current rollout state first
        if rollout_state is not None and rollout_env_ids is not None and rollout_env_ids.numel() > 0:
            env_id_matches = (rollout_env_ids == agent_id).nonzero(as_tuple=False)
            if env_id_matches.numel() > 0:
                batch_pos = int(env_id_matches[0].item())
                memory_vector = self._extract_at_position(rollout_state, batch_pos)

        # Fall back to stored state
        if memory_vector is None:
            memory_vector = self._extract_from_store(cortex_component, agent_id)

        return memory_vector

    def _extract_stack_output(self, cortex_component: Any, agent_id: int) -> Optional[torch.Tensor]:
        """Extract the CortexTD stack output (y vector) for a specific agent.

        The stack output is the vector that feeds into the action head, cached
        per agent slot in CortexTD._last_stack_output during forward passes.
        """
        output_cache = getattr(cortex_component, "_last_stack_output", None)
        if not output_cache or not isinstance(output_cache, dict):
            return None

        cached = output_cache.get(agent_id)
        if cached is None:
            return None

        return cached.flatten()

    def _extract_at_position(self, rollout_state: Any, batch_pos: int) -> Optional[torch.Tensor]:
        """Extract and flatten memory tensors for a specific batch position."""
        paths, leaves, _ = optree.tree_flatten_with_path(rollout_state, namespace="torch")

        memory_parts = []
        component_info = []
        for path, leaf in zip(paths, leaves, strict=True):
            if isinstance(leaf, torch.Tensor) and leaf.shape[0] > batch_pos:
                part = leaf[batch_pos].flatten()
                memory_parts.append(part)
                component_info.append(
                    {
                        "name": "/".join(str(p) for p in path),
                        "size": part.numel(),
                    }
                )

        if not memory_parts:
            return None

        if self.component_metadata is None:
            self.component_metadata = component_info

        return torch.cat(memory_parts, dim=0)

    def _extract_from_store(self, cortex_component: Any, agent_id: int) -> Optional[torch.Tensor]:
        """Extract memory from cortex stored state using agent_id as env_id."""
        try:
            if not hasattr(cortex_component, "_rollout_id2slot"):
                return None
            slot = cortex_component._rollout_id2slot.get(agent_id)
            if slot is None:
                return None
            if not hasattr(cortex_component, "_rollout_store_leaves") or not cortex_component._rollout_store_leaves:
                return None

            memory_parts = []
            for leaf in cortex_component._rollout_store_leaves:
                if isinstance(leaf, torch.Tensor) and leaf.shape[0] > slot:
                    memory_parts.append(leaf[slot].flatten())

            if not memory_parts:
                return None
            return torch.cat(memory_parts, dim=0)
        except Exception as e:
            logger.debug("Failed to extract Cortex memory from store for agent %d: %s", agent_id, e)
            return None

    def save(self):
        """Save logged data to JSON file with metadata."""
        if not self.enabled or self.output_file is None:
            return

        if not self.data:
            logger.warning("Doxascope: no data was logged for this simulation; nothing to save.")
            return

        metadata: Dict[str, Any] = {
            "resource_names": self.resource_names,
            "simulation_id": self.simulation_id,
            "agent_stat_keys": AGENT_STAT_KEYS,
        }
        if self.component_metadata is not None:
            metadata["component_metadata"] = self.component_metadata

        output = {
            "metadata": metadata,
            "timesteps": self.data,
        }

        with open(self.output_file, "w") as f:
            json.dump(output, f)
        file_size_bytes = self.output_file.stat().st_size
        file_size_mb = file_size_bytes / (1024 * 1024)
        logger.info("Doxascope data saved to %s (%.2f MB)", self.output_file.name, file_size_mb)


class DoxascopeEventHandler(SimulatorEventHandler):
    """Event handler that calls DoxascopeLogger on every simulation step."""

    def __init__(self, doxascope_logger: DoxascopeLogger):
        super().__init__()
        self._logger = doxascope_logger

    def on_step(self):
        super().on_step()
        if not self._logger.enabled:
            return
        env_grid_objects = self._sim.grid_objects()
        policies = self._sim._context.get("policies", [])

        # Set resource_names on first step if not already configured
        if self._logger.resource_names is None:
            self._logger.resource_names = self._sim.resource_names

        # Collect per-agent stats from the C++ simulator
        agent_stats: Dict[int, Dict[str, float]] = {}
        c_sim = self._sim._c_sim
        for agent_id in range(self._sim.num_agents):
            stats: Dict[str, float] = {}
            for key in AGENT_STAT_KEYS:
                val = c_sim.get_agent_stat(agent_id, key)
                if val is not None:
                    stats[key] = float(val)
            if stats:
                agent_stats[agent_id] = stats

        self._logger.log_timestep(
            policies=policies,
            env_grid_objects=env_grid_objects,
            object_type_names=self._sim.object_type_names,
            agent_stats=agent_stats or None,
        )

    def on_episode_end(self):
        """Save data when episode ends."""
        super().on_episode_end()
        self._logger.save()
