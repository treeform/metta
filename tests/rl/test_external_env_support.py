from __future__ import annotations

from contextlib import closing
from types import SimpleNamespace

import gymnasium as gym
import numpy as np
import torch
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig
from tensordict import TensorDict

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.default_future_latent import DefaultFutureLatentConfig
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.training import TrainingEnvironmentConfig, VectorizedTrainingEnvironment
from metta.rl.training.evaluator import EvaluatorConfig, ExternalEvaluator
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def test_policy_env_interface_from_spaces_for_box_observations() -> None:
    env_info = PolicyEnvInterface.from_spaces(
        observation_space=torchrl_box(shape=(4,)),
        action_space=torchrl_discrete(2),
        num_agents=1,
    )

    assert env_info.observation_kind == "box"
    assert env_info.observation_space.shape == (4,)
    assert env_info.observation_space.dtype == np.float32
    assert env_info.obs_height == 1
    assert env_info.obs_width == 4
    assert env_info.action_names == ["action_0", "action_1"]


def test_default_policy_supports_external_box_observations() -> None:
    env_info = PolicyEnvInterface.from_spaces(
        observation_space=torchrl_box(shape=(4,)),
        action_space=torchrl_discrete(2),
        num_agents=1,
    )
    policy = DefaultPolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[32], output_dim=32),
        cortex_num_layers=1,
        actor_hidden=32,
        critic_hidden=32,
    ).make_policy(env_info)
    policy.initialize_to_environment(env_info, torch.device("cpu"))

    total = 3
    td = TensorDict(
        {
            "env_obs": torch.randn(total, 4, dtype=torch.float32),
            "dones": torch.zeros(total, dtype=torch.float32),
            "truncateds": torch.zeros(total, dtype=torch.float32),
            "agent_slot_ids": torch.arange(total, dtype=torch.long).view(total, 1),
            "row_id": torch.arange(total, dtype=torch.long),
            "t_in_row": torch.zeros(total, dtype=torch.long),
            "batch": torch.full((total,), total, dtype=torch.long),
            "bptt": torch.ones(total, dtype=torch.long),
        },
        batch_size=[total],
    )

    out = policy(td)
    assert out["logits"].shape == (total, 2)
    assert out["actions"].shape == (total,)
    assert out["values"].shape == (total,)


def test_default_future_latent_policy_supports_external_box_observations() -> None:
    env_info = PolicyEnvInterface.from_spaces(
        observation_space=torchrl_box(shape=(4,)),
        action_space=torchrl_discrete(2),
        num_agents=1,
    )
    policy = DefaultFutureLatentConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[32], output_dim=32),
        cortex_num_layers=1,
        actor_hidden=32,
        critic_hidden=32,
        future_latent_hidden=32,
    ).make_policy(env_info)
    policy.initialize_to_environment(env_info, torch.device("cpu"))

    total = 3
    td = TensorDict(
        {
            "env_obs": torch.randn(total, 4, dtype=torch.float32),
            "dones": torch.zeros(total, dtype=torch.float32),
            "truncateds": torch.zeros(total, dtype=torch.float32),
            "agent_slot_ids": torch.arange(total, dtype=torch.long).view(total, 1),
            "row_id": torch.arange(total, dtype=torch.long),
            "t_in_row": torch.zeros(total, dtype=torch.long),
            "batch": torch.full((total,), total, dtype=torch.long),
            "bptt": torch.ones(total, dtype=torch.long),
        },
        batch_size=[total],
    )

    out = policy(td)
    assert out["logits"].shape == (total, 2)
    assert out["actions"].shape == (total,)
    assert out["values"].shape == (total,)
    assert out["future_latent_pred"].shape == (total, 32)


def test_vectorized_training_environment_supports_external_gymnasium_env() -> None:
    env_cfg = TrainingEnvironmentConfig(
        source="external",
        external=ExternalEnvironmentConfig(api="gymnasium", env_id="CartPole-v1"),
        vectorization="serial",
        async_factor=1,
        num_workers=1,
        forward_pass_minibatch_target_size=1,
    )
    with closing(VectorizedTrainingEnvironment(env_cfg)) as env:
        observations, rewards, dones, truncateds, teacher_actions, info, training_env_id, mask, num_steps = (
            env.get_observations()
        )

        assert env.policy_env_info.observation_kind == "box"
        assert tuple(env.single_observation_space.shape) == (4,)
        assert int(env.single_action_space.n) == 2
        assert observations.ndim == 2
        assert observations.shape[-1] == 4
        assert rewards.shape[0] == observations.shape[0]
        assert dones.shape[0] == observations.shape[0]
        assert truncateds.shape[0] == observations.shape[0]
        assert teacher_actions.shape[0] == observations.shape[0]
        assert isinstance(training_env_id, slice)
        assert num_steps == int(mask.sum().item())

        env.send_actions(np.zeros(observations.shape[0], dtype=np.int32))


def test_vectorized_training_environment_supports_native_external_training_env() -> None:
    env_cfg = TrainingEnvironmentConfig(
        source="external",
        curriculum=None,
        external=ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path="external_envs.popgym.make_popgym_puffer_env",
            kwargs={"env_id": "popgym-PositionOnlyCartPoleEasy-v0"},
        ),
        vectorization="multiprocessing",
        async_factor=2,
        num_workers=2,
        forward_pass_minibatch_target_size=4,
    )
    with closing(VectorizedTrainingEnvironment(env_cfg)) as env:
        observations, rewards, dones, truncateds, teacher_actions, info, training_env_id, mask, num_steps = (
            env.get_observations()
        )

        assert env.policy_env_info.observation_kind == "box"
        assert tuple(env.single_observation_space.shape) == (2,)
        assert int(env.single_action_space.n) == 2
        assert env.batch_info.batch_size == 4
        assert env.batch_info.num_envs == 4
        assert env.total_parallel_agents == 4
        assert observations.shape == (4, 2)
        assert rewards.shape == (4,)
        assert dones.shape == (4,)
        assert truncateds.shape == (4,)
        assert teacher_actions.shape == (4,)
        assert isinstance(info, list)
        assert isinstance(training_env_id, slice)
        assert num_steps == int(mask.sum().item()) == 4

        env.send_actions(np.zeros(observations.shape[0], dtype=np.int32))


def test_inspect_external_env_supports_native_cartpole() -> None:
    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path="external_envs.popgym.make_cartpole_puffer_env",
        )
    )

    assert env_info.num_agents == 1
    assert tuple(env_info.single_observation_space.shape) == (4,)
    assert int(env_info.single_action_space.n) == 2
    assert env_info.policy_env_info.observation_kind == "box"


def test_external_evaluator_supports_multi_agent_native_puffer(monkeypatch) -> None:
    env_config = ExternalEnvironmentConfig(api="native_puffer", factory_path="tests.fake.make_env")
    env_info = PolicyEnvInterface.from_spaces(
        observation_space=torchrl_box(shape=(2,)),
        action_space=torchrl_discrete(3),
        num_agents=5,
    )

    def reset(seed: int | None = None):
        assert seed == 7
        return np.zeros((5, 2), dtype=np.float32), []

    def step(actions: np.ndarray):
        assert actions.shape == (5,)
        observations = np.ones((5, 2), dtype=np.float32)
        rewards = np.asarray([1, 2, 3, 4, 5], dtype=np.float32)
        terminals = np.ones(5, dtype=bool)
        truncations = np.zeros(5, dtype=bool)
        return observations, rewards, terminals, truncations, []

    def fake_compute_actions(
        _self: ExternalEvaluator,
        _policy: object,
        *,
        observations: np.ndarray,
        dones: np.ndarray,
        truncateds: np.ndarray,
        t_in_row: int,
    ) -> np.ndarray:
        assert observations.shape == (5, 2)
        assert dones.shape == (5,)
        assert truncateds.shape == (5,)
        assert t_in_row == 0
        return np.zeros(5, dtype=np.int64)

    env = SimpleNamespace(reset=reset, step=step, close=lambda: None)
    policy = SimpleNamespace(reset=lambda: None, reset_memory=lambda: None)
    monkeypatch.setattr("metta.rl.training.evaluator.make_external_env", lambda _cfg: env)
    monkeypatch.setattr(ExternalEvaluator, "_compute_actions", fake_compute_actions)
    evaluator = ExternalEvaluator(
        config=EvaluatorConfig(epoch_interval=1),
        env_config=env_config,
        policy_env_info=env_info,
        device=torch.device("cpu"),
        seed=0,
    )

    episode_return, episode_length = evaluator._run_episode(policy, episode_seed=7)  # type: ignore[arg-type]

    assert episode_return == 3.0
    assert episode_length == 1


def test_inspect_external_env_uses_box_adapter_defaults() -> None:
    env_info = inspect_external_env(ExternalEnvironmentConfig(api="gymnasium", env_id="CartPole-v1"))

    assert env_info.num_agents == 1
    assert tuple(env_info.single_observation_space.shape) == (4,)
    assert int(env_info.single_action_space.n) == 2
    assert env_info.policy_env_info.observation_kind == "box"


def torchrl_box(*, shape: tuple[int, ...]):
    return gym.spaces.Box(low=-1.0, high=1.0, shape=shape, dtype=np.float32)


def torchrl_discrete(n: int):
    return gym.spaces.Discrete(n)
