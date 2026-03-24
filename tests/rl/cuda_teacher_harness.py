"""Shared harness for CUDA teacher correctness tests.

Provides utilities to compare a CUDA teacher kernel against a Nim reference
supervisor, running both on identical observations and reporting agreement.
"""

from __future__ import annotations

from typing import Callable

import numpy as np
import torch

from cogames.cli.mission import get_mission
from mettagrid.envs.mettagrid_puffer_env import MettaGridPufferEnv
from mettagrid.policy.loader import discover_and_register_policies
from mettagrid.policy.policy import PolicySpec
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Simulator


def make_teacher_env(
    mission: str,
    cogs: int,
    max_steps: int,
    supervisor_spec: PolicySpec,
    seed: int = 42,
) -> tuple[MettaGridPufferEnv, object, PolicyEnvInterface]:
    """Create a test environment with the given supervisor policy."""
    discover_and_register_policies("cogames.policy")
    discover_and_register_policies("cogames_agents.policy")

    _, env_cfg, _ = get_mission(mission, variants_arg=None, cogs=cogs)
    env_cfg.game.max_steps = max_steps

    simulator = Simulator()
    env = MettaGridPufferEnv(simulator, env_cfg, supervisor_policy_spec=supervisor_spec)
    env.reset(seed=seed)

    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    return env, env_cfg, policy_env_info


def run_comparison(
    mission: str,
    cogs: int,
    num_steps: int,
    supervisor_spec: PolicySpec,
    cuda_teacher_factory: Callable[[PolicyEnvInterface, torch.device], object],
    seed: int = 42,
    step_with: str = "noop",
) -> tuple[float, int, int]:
    """Run Nim and CUDA teachers on identical observations, return agreement stats.

    Args:
        mission: Mission config name.
        cogs: Number of cog agents.
        num_steps: Steps to simulate.
        supervisor_spec: Nim supervisor policy spec.
        cuda_teacher_factory: Callable(policy_env_info, device) -> cuda teacher with _cuda_step().
        seed: Environment seed.
        step_with: "noop" to step with noops (isolates decision logic from cascading divergence),
                   "nim" to step with Nim teacher actions (tests with actual gameplay).

    Returns:
        (agreement_pct, total_actions, matching_actions)
    """
    device = torch.device("cuda:0")
    env, env_cfg, policy_env_info = make_teacher_env(
        mission, cogs, max_steps=num_steps + 10, supervisor_spec=supervisor_spec, seed=seed
    )
    cuda_teacher = cuda_teacher_factory(policy_env_info, device)

    num_agents = env_cfg.game.num_agents
    action_names = list(policy_env_info.all_action_names)
    noop_idx = action_names.index("noop")

    total_actions = 0
    matching_actions = 0
    mismatches_by_step: list[dict] = []
    action_type_mismatches: dict[tuple[str, str], int] = {}

    for step_i in range(num_steps):
        obs = env.observations
        nim_actions = env.teacher_actions.copy()

        obs_gpu = torch.as_tensor(np.ascontiguousarray(obs), dtype=torch.uint8, device=device)
        cuda_actions_gpu = torch.zeros(num_agents, dtype=torch.int64, device=device)
        cuda_teacher._cuda_step(obs_gpu, cuda_actions_gpu)
        cuda_actions = cuda_actions_gpu.cpu().numpy().astype(np.int32)

        match = nim_actions == cuda_actions
        total_actions += num_agents
        matching_actions += int(match.sum())

        if not match.all():
            mismatches_by_step.append(
                {
                    "step": step_i,
                    "mismatched_agents": int((~match).sum()),
                    "nim": nim_actions[~match].tolist(),
                    "cuda": cuda_actions[~match].tolist(),
                }
            )
            for a in range(num_agents):
                if not match[a]:
                    key = (action_names[nim_actions[a]], action_names[cuda_actions[a]])
                    action_type_mismatches[key] = action_type_mismatches.get(key, 0) + 1

        if step_with == "nim":
            env.step(nim_actions)
        else:
            env.step(np.full(num_agents, noop_idx, dtype=np.int32))

    env.close()

    agreement_pct = 100.0 * matching_actions / total_actions if total_actions > 0 else 0.0
    print(f"\n=== {mission} (cogs={cogs}, seed={seed}, step_with={step_with}) ===")
    print(f"Steps: {num_steps}, Agents: {num_agents}")
    print(f"Matching: {matching_actions}/{total_actions} ({agreement_pct:.1f}%)")
    print(f"Mismatched steps: {len(mismatches_by_step)}/{num_steps}")

    if mismatches_by_step:
        print("First 5 mismatches:")
        for m in mismatches_by_step[:5]:
            print(f"  Step {m['step']}: {m['mismatched_agents']} agents differ")
            print(f"    Nim:  {m['nim'][:5]}")
            print(f"    CUDA: {m['cuda'][:5]}")

    if action_type_mismatches:
        print("Mismatch breakdown:")
        for (nim_a, cuda_a), count in sorted(action_type_mismatches.items(), key=lambda x: -x[1])[:10]:
            print(f"  Nim={nim_a} vs CUDA={cuda_a}: {count}")

    return agreement_pct, total_actions, matching_actions
