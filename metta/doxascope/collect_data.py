#!/usr/bin/env python3
"""
Doxascope data collection script.

Runs a policy in machina1_open_world and captures per-timestep memory vectors,
positions, and inventory using DoxascopeLogger + DoxascopeEventHandler.

Usage:
    python -m metta.doxascope.collect_data \
        --policy-uri "metta://policy/relh.cogsguard.cinky_teacher.50b.20260416b:v12" \
        --num-episodes 3 \
        --max-steps 2000 \
        --output-dir ./train_dir/doxascope/raw_data/cinky_teacher/ \
        --device cuda:0
"""

import argparse
import logging
import uuid
from typing import Any, Sequence

from safetensors import safe_open

logger = logging.getLogger(__name__)


def _patch_env_interface_for_checkpoint(
    env_interface: Any,
    policy_specs: Sequence[Any],
    env_config: Any = None,
) -> Any:
    """Patch PolicyEnvInterface to match checkpoint weight shapes.

    Older checkpoints may have different obs features, combined action heads,
    or different agent counts. This reads checkpoint weights to detect
    mismatches and adjusts the env interface accordingly.
    """
    if not policy_specs or not policy_specs[0].data_path:
        return env_interface

    data_path = policy_specs[0].data_path
    with safe_open(data_path, framework="pt") as f:
        keys = f.keys()

        checkpoint_obs_channels = None
        for k in keys:
            if "obs_norm" in k:
                checkpoint_obs_channels = f.get_tensor(k).shape[1]
                break
            if "cnn1.weight" in k:
                checkpoint_obs_channels = f.get_tensor(k).shape[1]
                break

        checkpoint_action_count = None
        for k in keys:
            if "actor_head" in k and "bias" in k:
                checkpoint_action_count = f.get_tensor(k).shape[0]
                break

        checkpoint_num_slots = None
        for k in keys:
            if ".adapter_A" in k:
                checkpoint_num_slots = f.get_tensor(k).shape[0]
                break

    current_obs_channels = len(env_interface.obs_features)
    current_action_count = len(env_interface.action_names) + len(env_interface.vibe_action_names)

    patched = False

    if checkpoint_obs_channels is not None and checkpoint_obs_channels != current_obs_channels:
        if checkpoint_obs_channels < current_obs_channels:
            logger.info(
                "Patching obs features: checkpoint expects %d, env has %d (trimming %d)",
                checkpoint_obs_channels,
                current_obs_channels,
                current_obs_channels - checkpoint_obs_channels,
            )
            env_interface.obs_features = env_interface.obs_features[:checkpoint_obs_channels]
            patched = True

    if checkpoint_action_count is not None and checkpoint_action_count != len(env_interface.action_names):
        if checkpoint_action_count == current_action_count:
            logger.info(
                "Patching actions: merging %d vibe actions into primary actions for combined %d-action head",
                len(env_interface.vibe_action_names),
                current_action_count,
            )
            env_interface.action_names = env_interface.action_names + env_interface.vibe_action_names
            env_interface.vibe_action_names = []
            patched = True

    if checkpoint_num_slots is not None and checkpoint_num_slots > env_interface.num_agents:
        logger.info(
            "Patching num_agents: checkpoint routed adapter has %d slots, env has %d agents. "
            "Environment will be rebuilt with updated agent count.",
            checkpoint_num_slots,
            env_interface.num_agents,
        )
        env_interface.num_agents = checkpoint_num_slots
        if env_config is not None:
            env_config.game.num_agents = checkpoint_num_slots
        env_interface._needs_env_rebuild = True
        patched = True

    if patched:
        logger.info("PolicyEnvInterface patched to match checkpoint dimensions")

    return env_interface


def run_collection(
    policy_uri: str,
    num_episodes: int = 3,
    max_steps: int = 2000,
    num_agents: int = 8,
    output_dir: str = "./train_dir/doxascope/raw_data/",
    device: str = "cuda:0",
    seed: int = 42,
):
    """Run doxascope data collection.

    Loads a policy, creates a machina1_open_world environment, and runs
    episodes while capturing memory vectors, positions, and inventory.
    """

    from cogsguard.missions.machina_1 import make_machina1_mission  # noqa: PLC0415

    from metta.doxascope.collect import DoxascopeEventHandler, DoxascopeLogger  # noqa: PLC0415
    from mettagrid.policy.loader import PolicyEnvInterface, initialize_or_load_policy  # noqa: PLC0415
    from mettagrid.runner.rollout import resolve_env_for_seed  # noqa: PLC0415
    from mettagrid.simulator.rollout import Rollout  # noqa: PLC0415
    from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri  # noqa: PLC0415

    # Resolve the policy URI to a PolicySpec
    logger.info("Resolving policy URI: %s", policy_uri)
    policy_spec = policy_spec_from_uri(policy_uri, device=device)
    logger.info("Policy spec resolved: class_path=%s", policy_spec.class_path)

    # Create the machina1 mission and environment
    logger.info("Creating machina1_open_world environment (num_agents=%d, max_steps=%d)", num_agents, max_steps)
    mission = make_machina1_mission(num_agents=num_agents, max_steps=max_steps)
    env_cfg = mission.make_env()

    # Create env interface and patch for checkpoint compatibility
    env_for_rollout = resolve_env_for_seed(env_cfg, seed)
    env_interface = PolicyEnvInterface.from_mg_cfg(env_for_rollout)
    env_interface = _patch_env_interface_for_checkpoint(
        env_interface,
        [policy_spec],
        env_config=env_cfg,
    )

    # Rebuild environment if agent count was patched (map needs correct spawn points)
    if getattr(env_interface, "_needs_env_rebuild", False):
        del env_interface._needs_env_rebuild
        logger.info("Rebuilding mission with updated num_agents=%d", env_cfg.game.num_agents)
        mission = make_machina1_mission(num_agents=env_cfg.game.num_agents, max_steps=max_steps)
        env_cfg = mission.make_env()

    # Load the policy
    logger.info("Loading policy...")
    multi_policy = initialize_or_load_policy(env_interface, policy_spec)
    multi_policy.configure_action_timeout_ms(30000)  # generous timeout for collection
    logger.info("Policy loaded successfully")

    # Run episodes
    num_sim_agents = env_cfg.game.num_agents

    for episode_idx in range(num_episodes):
        episode_seed = seed + episode_idx
        simulation_id = f"collect_{uuid.uuid4().hex[:12]}"

        # Create logger for this episode
        doxascope_logger = DoxascopeLogger(
            enabled=True,
            simulation_id=simulation_id,
            output_dir=output_dir,
        )
        doxascope_logger.configure(policy_uri=policy_uri)

        # Create event handler
        handler = DoxascopeEventHandler(doxascope_logger)

        # Create per-agent policies
        agent_policies = [multi_policy.agent_policy(agent_id) for agent_id in range(num_sim_agents)]

        # Reset policies for each episode
        for policy in agent_policies:
            policy.reset()

        logger.info(
            "Starting episode %d/%d (seed=%d, simulation_id=%s)",
            episode_idx + 1,
            num_episodes,
            episode_seed,
            simulation_id,
        )

        # Create and run rollout with our event handler
        env_for_episode = resolve_env_for_seed(env_cfg, episode_seed)
        rollout = Rollout(
            config=env_for_episode,
            policies=agent_policies,
            max_action_time_ms=30000,
            seed=episode_seed,
            event_handlers=[handler],
        )
        rollout.run_until_done()

        # Data is saved automatically by the event handler's on_episode_end

        # Report results
        num_timesteps = len(doxascope_logger.data)
        num_agents_captured = sum(len(ts["agents"]) for ts in doxascope_logger.data) if doxascope_logger.data else 0
        logger.info(
            "Episode %d/%d complete: %d timesteps, %d agent records",
            episode_idx + 1,
            num_episodes,
            num_timesteps,
            num_agents_captured,
        )

        if doxascope_logger.data and doxascope_logger.data[0]["agents"]:
            first_agent = doxascope_logger.data[0]["agents"][0]
            mem_dim = len(first_agent["memory_vector"])
            logger.info("  memory_vector dim: %d", mem_dim)
            if "stack_output" in first_agent:
                stack_dim = len(first_agent["stack_output"])
                logger.info("  stack_output dim: %d", stack_dim)
            else:
                logger.info("  stack_output: not captured")
            logger.info("  first position: %s", first_agent["position"])
            logger.info("  first inventory: %s", first_agent["inventory"])

    logger.info("Collection complete. Output directory: %s", output_dir)


def main():
    parser = argparse.ArgumentParser(
        description="Collect doxascope data from a policy running in machina1_open_world",
    )
    parser.add_argument(
        "--policy-uri",
        type=str,
        required=True,
        help="Policy URI (e.g. metta://policy/relh.cogsguard.cinky_teacher.50b.20260416b:v12)",
    )
    parser.add_argument(
        "--num-episodes",
        type=int,
        default=3,
        help="Number of episodes to run (default: 3)",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=2000,
        help="Max steps per episode (default: 2000)",
    )
    parser.add_argument(
        "--num-agents",
        type=int,
        default=8,
        help="Number of agents in the environment (default: 8)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="./train_dir/doxascope/raw_data/",
        help="Output directory for doxascope JSON files",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="cuda:0",
        help="Device for policy inference (default: cuda:0)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed (default: 42)",
    )

    args = parser.parse_args()

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    run_collection(
        policy_uri=args.policy_uri,
        num_episodes=args.num_episodes,
        max_steps=args.max_steps,
        num_agents=args.num_agents,
        output_dir=args.output_dir,
        device=args.device,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
