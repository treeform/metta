from types import SimpleNamespace
from typing import cast

import pytest
import torch
from tensordict import TensorDict
from torchrl.data import Composite

from metta.agent.policy import Policy
from metta.rl.loss.dreamer_v3 import DreamerV3AuxConfig, DreamerV3AuxLoss
from metta.rl.training import ComponentContext, TrainingEnvironment
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

try:
    from gymnasium import spaces as gym_spaces
except ImportError:  # pragma: no cover
    from gym import spaces as gym_spaces  # type: ignore[no-redef]


class _StubPolicy(Policy):
    def __init__(self, policy_env_info: PolicyEnvInterface | None = None) -> None:
        if policy_env_info is None:
            from mettagrid.config.mettagrid_config import MettaGridConfig  # noqa: PLC0415

            policy_env_info = PolicyEnvInterface.from_mg_cfg(MettaGridConfig())
        super().__init__(policy_env_info)
        self._device = torch.device("cpu")

    def forward(self, td: TensorDict, action: torch.Tensor | None = None) -> TensorDict:
        return td

    def get_agent_experience_spec(self) -> Composite:
        return Composite()

    def initialize_to_environment(self, env_metadata, device: torch.device) -> None:
        return None

    @property
    def device(self) -> torch.device:
        return self._device

    def reset_memory(self) -> None:
        return None


def _policy_env_info(*, action_dim: int = 2, vibe_action_names: list[str] | None = None) -> PolicyEnvInterface:
    resolved_vibe_action_names = [] if vibe_action_names is None else vibe_action_names
    return PolicyEnvInterface(
        obs_features=[],
        tags=[],
        action_names=[f"action_{idx}" for idx in range(action_dim)],
        vibe_action_names=resolved_vibe_action_names,
        num_agents=1,
        observation_shape=(1, 1),
        egocentric_shape=(1, 1),
    )


def _build_loss(
    *,
    horizon: int = 1,
    action_dim: int = 2,
    vibe_action_names: list[str] | None = None,
) -> DreamerV3AuxLoss:
    policy_env_info = _policy_env_info(action_dim=action_dim, vibe_action_names=vibe_action_names)
    policy = _StubPolicy(policy_env_info)
    trainer_cfg = SimpleNamespace()
    vec_env = cast(
        TrainingEnvironment,
        SimpleNamespace(
            single_action_space=gym_spaces.Discrete(action_dim),
            policy_env_info=policy_env_info,
        ),
    )
    cfg = DreamerV3AuxConfig(
        rollout_horizon=horizon,
        hidden_dims=[],
        learning_rate=1e-3,
        consistency_coef=1.0,
        reward_coef=1.0,
        value_coef=1.0,
        continue_coef=1.0,
        representation_coef=1.0,
    )
    return cfg.create(policy, trainer_cfg, vec_env, torch.device("cpu"), "dreamer_v3_aux")


def test_dreamer_v3_aux_loss_matches_exact_one_step_targets() -> None:
    loss = _build_loss(horizon=1)
    loss._ensure_world_model(latent_dim=2)

    reward_targets = torch.log1p(torch.tensor([1.0, 2.0]))
    value_targets = torch.log1p(torch.tensor([1.0, 2.0]))

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.transition_net.weight[:, 2:] = torch.eye(2)

        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.reward_net.weight[0, 2:] = reward_targets

        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()
        loss.world_model.value_net.weight[0, :] = torch.tensor(
            [value_targets[0], value_targets[1] - value_targets[0]],
        )

        loss.world_model.continue_net.weight.zero_()
        loss.world_model.continue_net.bias.fill_(20.0)

    policy_td = TensorDict(
        {
            "core": torch.tensor(
                [
                    [
                        [0.0, 0.0],
                        [1.0, 0.0],
                        [1.0, 1.0],
                    ]
                ],
                dtype=torch.float32,
            )
        },
        batch_size=[1, 3],
    )
    sampled_mb = TensorDict(
        {
            "actions": torch.tensor([[0, 1, 0]], dtype=torch.long),
            "rewards": torch.tensor([[1.0, 2.0, 0.0]], dtype=torch.float32),
            "returns": torch.tensor([[0.0, 1.0, 2.0]], dtype=torch.float32),
            "dones": torch.zeros((1, 3), dtype=torch.bool),
            "truncateds": torch.zeros((1, 3), dtype=torch.bool),
        },
        batch_size=[1, 3],
    )
    shared_loss_data = TensorDict({"policy_td": policy_td, "sampled_mb": sampled_mb}, batch_size=[])

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["dreamer_v3_model_loss"][-1] == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["dreamer_v3_representation_loss"][-1] == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["dreamer_v3_continue_loss"][-1] == pytest.approx(0.0, abs=1e-6)


def test_dreamer_v3_aux_loss_trains_continue_without_crossing_done_boundaries() -> None:
    loss = _build_loss(horizon=1)
    loss._ensure_world_model(latent_dim=2)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()
        loss.world_model.continue_net.weight.zero_()
        loss.world_model.continue_net.bias.zero_()
        loss.world_model.continue_net.weight[0, 0] = 20.0

    policy_td = TensorDict(
        {
            "core": torch.tensor(
                [
                    [
                        [-1.0, 0.0],
                        [1.0, 0.0],
                        [1.0, 0.0],
                    ]
                ],
                dtype=torch.float32,
            )
        },
        batch_size=[1, 3],
    )
    sampled_mb = TensorDict(
        {
            "actions": torch.tensor([[0, 0, 0]], dtype=torch.long),
            "rewards": torch.zeros((1, 3), dtype=torch.float32),
            "returns": torch.zeros((1, 3), dtype=torch.float32),
            "dones": torch.tensor([[1, 0, 0]], dtype=torch.bool),
            "truncateds": torch.zeros((1, 3), dtype=torch.bool),
        },
        batch_size=[1, 3],
    )
    shared_loss_data = TensorDict({"policy_td": policy_td, "sampled_mb": sampled_mb}, batch_size=[])

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["dreamer_v3_continue_loss"][-1] == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["dreamer_v3_valid_fraction"][-1] == pytest.approx(0.5, rel=1e-6)


def test_dreamer_v3_aux_loss_does_not_mutate_terminal_flags() -> None:
    loss = _build_loss(horizon=1)
    minibatch = TensorDict(
        {
            "dones": torch.zeros((1, 3), dtype=torch.bool),
            "truncateds": torch.tensor([[1, 0, 0]], dtype=torch.bool),
        },
        batch_size=[1, 3],
    )

    original_dones = minibatch["dones"].clone()
    targets = loss._continue_targets(minibatch)

    assert torch.equal(minibatch["dones"], original_dones)
    assert torch.equal(targets, torch.tensor([[0.0, 1.0]], dtype=torch.float32))


def test_dreamer_v3_aux_loss_conditions_on_vibe_actions() -> None:
    loss = _build_loss(horizon=1, vibe_action_names=["change_vibe_default", "change_vibe_junction"])
    loss._ensure_world_model(latent_dim=1)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.transition_net.weight[0, 3:] = torch.tensor([1.0, 2.0])
        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()
        loss.world_model.continue_net.weight.zero_()
        loss.world_model.continue_net.bias.fill_(20.0)

    policy_td = TensorDict(
        {
            "core": torch.tensor(
                [
                    [[0.0], [1.0]],
                    [[0.0], [2.0]],
                ],
                dtype=torch.float32,
            )
        },
        batch_size=[2, 2],
    )
    sampled_mb = TensorDict(
        {
            "actions": torch.tensor([[0, 0], [0, 0]], dtype=torch.long),
            "vibe_actions": torch.tensor([[0, 0], [1, 0]], dtype=torch.long),
            "rewards": torch.zeros((2, 2), dtype=torch.float32),
            "returns": torch.zeros((2, 2), dtype=torch.float32),
            "dones": torch.zeros((2, 2), dtype=torch.bool),
            "truncateds": torch.zeros((2, 2), dtype=torch.bool),
        },
        batch_size=[2, 2],
    )
    shared_loss_data = TensorDict({"policy_td": policy_td, "sampled_mb": sampled_mb}, batch_size=[])

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)


def test_dreamer_v3_aux_loss_strict_load_allows_uninitialized_checkpoint() -> None:
    source = _build_loss()
    state = source.state_dict()

    restored = _build_loss()
    missing, unexpected = restored.load_state_dict(state, strict=True)

    assert missing == []
    assert unexpected == []


def test_dreamer_v3_aux_loss_strict_load_restores_initialized_optimizer_state() -> None:
    source = _build_loss(horizon=1)
    policy_td = TensorDict(
        {"core": torch.tensor([[[0.0, 0.0], [1.0, 0.0]]], dtype=torch.float32)},
        batch_size=[1, 2],
    )
    sampled_mb = TensorDict(
        {
            "actions": torch.tensor([[0, 1]], dtype=torch.long),
            "rewards": torch.tensor([[0.0, 0.0]], dtype=torch.float32),
            "returns": torch.tensor([[0.0, 0.0]], dtype=torch.float32),
            "dones": torch.zeros((1, 2), dtype=torch.bool),
            "truncateds": torch.zeros((1, 2), dtype=torch.bool),
        },
        batch_size=[1, 2],
    )
    shared_loss_data = TensorDict({"policy_td": policy_td, "sampled_mb": sampled_mb}, batch_size=[])
    context = cast(ComponentContext, SimpleNamespace())
    source.run_train(shared_loss_data, context, mb_idx=0)
    state = source.state_dict()

    restored = _build_loss(horizon=1)
    missing, unexpected = restored.load_state_dict(state, strict=True)

    assert missing == []
    assert unexpected == []
    assert restored.world_model is not None
    assert restored.world_model_opt is not None
    assert restored.world_model_opt.state
