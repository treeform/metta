from __future__ import annotations

import random
from typing import cast

import numpy as np
import pytest
import torch
from tensordict import TensorDict

from metta.agent.policy import Policy
from metta.agent.utils import ensure_sequence_metadata
from metta.rl.checkpoint_manager import CheckpointManager
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env, make_external_env
from metta.rl.training import EvaluatorConfig
from mettagrid.policy.loader import initialize_or_load_policy
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri
from recipes.external import cartpole


def _compute_actions(
    policy: Policy,
    *,
    observations: np.ndarray,
    dones: np.ndarray,
    truncateds: np.ndarray,
    t_in_row: int,
) -> np.ndarray:
    batch_size = int(observations.shape[0])
    device = policy.device
    td = TensorDict(
        {
            "env_obs": torch.as_tensor(observations, device=device),
            "dones": torch.as_tensor(dones, dtype=torch.float32, device=device),
            "truncateds": torch.as_tensor(truncateds, dtype=torch.float32, device=device),
            "agent_slot_ids": torch.arange(batch_size, dtype=torch.long, device=device).unsqueeze(1),
            "row_id": torch.arange(batch_size, dtype=torch.long, device=device),
            "t_in_row": torch.full((batch_size,), t_in_row, dtype=torch.long, device=device),
        },
        batch_size=[batch_size],
    )
    ensure_sequence_metadata(td, batch_size=batch_size, time_steps=1)
    with torch.no_grad():
        policy.forward(td)
    return td["actions"].detach().to(device="cpu", dtype=torch.long).numpy()


def _evaluate_policy(policy: Policy, env_cfg: ExternalEnvironmentConfig, *, episodes: int = 8) -> float:
    returns: list[float] = []
    for episode_seed in range(episodes):
        env = make_external_env(env_cfg)
        try:
            policy.reset()
            policy.reset_memory()
            if env_cfg.api == "native_puffer":
                observations, _infos = env.reset(seed=episode_seed)
                dones = np.zeros(1, dtype=np.float32)
                truncateds = np.zeros(1, dtype=np.float32)
                total_reward = 0.0
                t_in_row = 0

                while not (bool(dones[0]) or bool(truncateds[0])):
                    action = _compute_actions(
                        policy,
                        observations=observations,
                        dones=dones,
                        truncateds=truncateds,
                        t_in_row=t_in_row,
                    )
                    observations, rewards, terminals, truncations, _infos = env.step(action)
                    total_reward += float(rewards[0])
                    dones = terminals.astype(np.float32, copy=False)
                    truncateds = truncations.astype(np.float32, copy=False)
                    t_in_row += 1

                returns.append(total_reward)
                continue

            observation, _info = env.reset(seed=episode_seed)
            done = False
            truncated = False
            total_reward = 0.0
            t_in_row = 0
            while not (done or truncated):
                action = int(
                    _compute_actions(
                        policy,
                        observations=np.expand_dims(observation, axis=0),
                        dones=np.asarray([done], dtype=np.float32),
                        truncateds=np.asarray([truncated], dtype=np.float32),
                        t_in_row=t_in_row,
                    )[0]
                )
                observation, reward, done, truncated, _info = env.step(action)
                total_reward += float(reward)
                t_in_row += 1
            returns.append(total_reward)
        finally:
            env.close()
    return float(np.mean(returns))


def _configure_cartpole_learning_probe(tool, tmp_path) -> ExternalEnvironmentConfig:
    tool.run = "cartpole-learning-test"
    tool.disable_macbook_optimize = True
    tool.system = tool.system.model_copy(
        update={
            "data_dir": tmp_path,
            "device": "cpu",
            "local_only": True,
            "seed": 7,
        }
    )
    tool.training_env.vectorization = "serial"
    tool.training_env.auto_workers = False
    tool.training_env.num_workers = 1
    tool.training_env.async_factor = 1
    tool.training_env.forward_pass_minibatch_target_size = 4
    tool.stats_server_uri = None
    tool.stats_reporter = tool.stats_reporter.model_copy(update={"report_to_console": False, "report_to_wandb": False})
    tool.evaluator = EvaluatorConfig(epoch_interval=0, evaluate_local=False, skip_git_check=True)
    tool.checkpointer.epoch_interval = 128
    tool.trainer = tool.trainer.model_copy(
        update={
            "total_timesteps": 3072,
            "batch_size": 32,
            "minibatch_size": 32,
            "bptt_horizon": 8,
        }
    )
    tool.apply_defaults_and_mutations({})
    tool.wandb.enabled = False
    assert tool.training_env.external is not None
    return tool.training_env.external


@pytest.mark.slow
def test_cartpole_recipe_small_validation_run_saves_and_loads_checkpoint(tmp_path) -> None:
    tool = cartpole.train()
    env_cfg = _configure_cartpole_learning_probe(tool, tmp_path)
    env_info = inspect_external_env(env_cfg)
    architecture = tool.policy_assets["learner0"].architecture
    assert architecture is not None

    seed = int(tool.system.seed)
    torch.manual_seed(seed)
    np.random.seed(seed)
    random.seed(seed)
    torch_state = torch.random.get_rng_state()
    np_state = np.random.get_state()
    py_state = random.getstate()

    baseline_policy = cast(Policy, architecture.make_policy(env_info.policy_env_info))
    baseline_policy.initialize_to_environment(env_info.policy_env_info, torch.device("cpu"))
    baseline_policy.eval()
    baseline_return = _evaluate_policy(baseline_policy, env_cfg)

    # Restoring RNG state keeps the learner initialization independent of the baseline probe.
    torch.random.set_rng_state(torch_state)
    np.random.set_state(np_state)
    random.setstate(py_state)

    result = tool.invoke({})
    assert result == 0

    checkpoint_manager = CheckpointManager(run=tool.run, system_cfg=tool.system)
    latest_checkpoint = checkpoint_manager.get_latest_checkpoint()
    assert latest_checkpoint is not None

    trained_policy = cast(
        Policy,
        initialize_or_load_policy(
            env_info.policy_env_info,
            policy_spec_from_uri(latest_checkpoint),
            device_override="cpu",
        ),
    )
    trained_policy.eval()
    trained_return = _evaluate_policy(trained_policy, env_cfg)

    assert np.isfinite(baseline_return)
    assert np.isfinite(trained_return)
    assert trained_return >= 10.0
    assert trained_return >= 0.5 * baseline_return
