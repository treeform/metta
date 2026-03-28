from types import SimpleNamespace
from typing import cast

import pytest
import torch
from tensordict import TensorDict
from torchrl.data import Composite

from metta.agent.policy import Policy
from metta.rl.training import ComponentContext, TrainingEnvironment
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

try:
    from gymnasium import spaces as gym_spaces
except ImportError:  # pragma: no cover
    from gym import spaces as gym_spaces  # type: ignore[no-redef]

from metta.rl.loss.tdmpc2 import TDMPC2AuxConfig, TDMPC2AuxLoss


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


def _build_loss(*, horizon: int = 1, num_primary_actions: int = 2, num_vibe_actions: int = 0) -> TDMPC2AuxLoss:
    policy = _StubPolicy()
    trainer_cfg = SimpleNamespace()
    vec_env = cast(
        TrainingEnvironment,
        SimpleNamespace(
            single_action_space=gym_spaces.Discrete(num_primary_actions),
            policy_env_info=SimpleNamespace(vibe_action_names=[f"vibe_{idx}" for idx in range(num_vibe_actions)]),
        ),
    )
    cfg = TDMPC2AuxConfig(
        rollout_horizon=horizon,
        hidden_dims=[],
        learning_rate=1e-3,
        consistency_coef=1.0,
        reward_coef=1.0,
        value_coef=1.0,
        representation_coef=1.0,
    )
    return cfg.create(policy, trainer_cfg, vec_env, torch.device("cpu"), "tdmpc2_aux")


def test_tdmpc2_aux_loss_matches_exact_one_step_targets() -> None:
    loss = _build_loss(horizon=1)
    loss._ensure_world_model(latent_dim=2)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.transition_net.weight[:, 2:] = torch.eye(2)

        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.reward_net.weight[0, 2:] = torch.tensor([1.0, 2.0])

        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()
        loss.world_model.value_net.weight[0, :] = torch.tensor([1.0, 1.0])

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
    shared_loss_data = TensorDict(
        {
            "policy_td": policy_td,
            "sampled_mb": sampled_mb,
        },
        batch_size=[],
    )

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_model_loss"][-1] == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_representation_loss"][-1] == pytest.approx(0.0, abs=1e-6)


def test_tdmpc2_aux_loss_falls_back_to_advantages_plus_values_when_returns_missing() -> None:
    loss = _build_loss(horizon=1)
    loss._ensure_world_model(latent_dim=2)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.transition_net.weight[:, 2:] = torch.eye(2)

        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.reward_net.weight[0, 2:] = torch.tensor([1.0, 2.0])

        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()
        loss.world_model.value_net.weight[0, :] = torch.tensor([1.0, 1.0])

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
            "values": torch.tensor([[1.0, 1.0, 1.0]], dtype=torch.float32),
            "dones": torch.zeros((1, 3), dtype=torch.bool),
            "truncateds": torch.zeros((1, 3), dtype=torch.bool),
        },
        batch_size=[1, 3],
    )
    shared_loss_data = TensorDict(
        {
            "policy_td": policy_td,
            "sampled_mb": sampled_mb,
            "advantages": torch.tensor([[-1.0, 0.0, 1.0]], dtype=torch.float32),
        },
        batch_size=[],
    )

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_model_loss"][-1] == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_representation_loss"][-1] == pytest.approx(0.0, abs=1e-6)


def test_tdmpc2_aux_loss_skips_representation_path_when_coef_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    loss = _build_loss(horizon=1)
    loss.cfg.representation_coef = 0.0
    loss._ensure_world_model(latent_dim=2)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()

    def _boom(*args, **kwargs):
        raise AssertionError("representation path should be skipped when representation_coef=0")

    monkeypatch.setattr(loss, "_compute_representation_loss", _boom)

    shared_loss_data = TensorDict(
        {
            "policy_td": TensorDict({"core": torch.zeros((1, 3, 2), dtype=torch.float32)}, batch_size=[1, 3]),
            "sampled_mb": TensorDict(
                {
                    "actions": torch.zeros((1, 3), dtype=torch.long),
                    "rewards": torch.zeros((1, 3), dtype=torch.float32),
                    "returns": torch.zeros((1, 3), dtype=torch.float32),
                    "dones": torch.zeros((1, 3), dtype=torch.bool),
                    "truncateds": torch.zeros((1, 3), dtype=torch.bool),
                },
                batch_size=[1, 3],
            ),
        },
        batch_size=[],
    )

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)


def test_tdmpc2_aux_loss_records_model_metrics_when_representation_metrics_differ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loss = _build_loss(horizon=1)

    def _fake_rollout_loss(**kwargs):
        _ = kwargs
        return (
            torch.tensor(1.0, dtype=torch.float32, requires_grad=True),
            {
                "consistency_loss": 1.0,
                "reward_loss": 2.0,
                "value_loss": 3.0,
                "valid_fraction": 0.25,
            },
        )

    def _fake_representation_loss(**kwargs):
        _ = kwargs
        return (
            torch.tensor(4.0, dtype=torch.float32),
            {
                "consistency_loss": 10.0,
                "reward_loss": 20.0,
                "value_loss": 30.0,
                "valid_fraction": 0.75,
            },
        )

    monkeypatch.setattr(loss, "_compute_rollout_loss", _fake_rollout_loss)
    monkeypatch.setattr(loss, "_compute_representation_loss", _fake_representation_loss)
    monkeypatch.setattr(loss, "_optimize_world_model", lambda model_loss: None)

    shared_loss_data = TensorDict(
        {
            "policy_td": TensorDict({"core": torch.zeros((1, 3, 2), dtype=torch.float32)}, batch_size=[1, 3]),
            "sampled_mb": TensorDict(
                {
                    "actions": torch.zeros((1, 3), dtype=torch.long),
                    "rewards": torch.zeros((1, 3), dtype=torch.float32),
                    "returns": torch.zeros((1, 3), dtype=torch.float32),
                    "dones": torch.zeros((1, 3), dtype=torch.bool),
                    "truncateds": torch.zeros((1, 3), dtype=torch.bool),
                },
                batch_size=[1, 3],
            ),
        },
        batch_size=[],
    )

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(4.0)
    assert loss.loss_tracker["tdmpc2_model_loss"][-1] == pytest.approx(1.0)
    assert loss.loss_tracker["tdmpc2_representation_loss"][-1] == pytest.approx(4.0)
    assert loss.loss_tracker["tdmpc2_consistency_loss"][-1] == pytest.approx(1.0)
    assert loss.loss_tracker["tdmpc2_reward_loss"][-1] == pytest.approx(2.0)
    assert loss.loss_tracker["tdmpc2_value_loss"][-1] == pytest.approx(3.0)
    assert loss.loss_tracker["tdmpc2_valid_fraction"][-1] == pytest.approx(0.25)


def test_tdmpc2_aux_loss_uses_split_vibe_actions_when_present() -> None:
    loss = _build_loss(horizon=1, num_primary_actions=2, num_vibe_actions=2)
    loss._ensure_world_model(latent_dim=2)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.transition_net.weight[0, 2:] = torch.tensor([1.0, 2.0, 0.0, 0.0])
        loss.world_model.transition_net.weight[1, 2:] = torch.tensor([0.0, 0.0, 1.0, 2.0])

        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.reward_net.weight[0, 2:] = torch.tensor([1.0, 2.0, 10.0, 20.0])

        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()
        loss.world_model.value_net.weight[0, :] = torch.tensor([1.0, 1.0])

    policy_td = TensorDict(
        {
            "core": torch.tensor(
                [
                    [
                        [0.0, 0.0],
                        [1.0, 2.0],
                        [3.0, 3.0],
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
            "vibe_actions": torch.tensor([[1, 0, 0]], dtype=torch.long),
            "rewards": torch.tensor([[21.0, 12.0, 0.0]], dtype=torch.float32),
            "returns": torch.tensor([[0.0, 3.0, 6.0]], dtype=torch.float32),
            "dones": torch.zeros((1, 3), dtype=torch.bool),
            "truncateds": torch.zeros((1, 3), dtype=torch.bool),
        },
        batch_size=[1, 3],
    )
    shared_loss_data = TensorDict(
        {
            "policy_td": policy_td,
            "sampled_mb": sampled_mb,
        },
        batch_size=[],
    )

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_model_loss"][-1] == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_representation_loss"][-1] == pytest.approx(0.0, abs=1e-6)


def test_tdmpc2_aux_loss_does_not_mutate_terminal_flags() -> None:
    loss = _build_loss(horizon=1)
    minibatch = TensorDict(
        {
            "dones": torch.zeros((1, 3), dtype=torch.bool),
            "truncateds": torch.tensor([[1, 0, 0]], dtype=torch.bool),
        },
        batch_size=[1, 3],
    )

    original_dones = minibatch["dones"].clone()
    mask = loss._valid_transition_mask(minibatch)

    assert torch.equal(minibatch["dones"], original_dones)
    assert torch.equal(mask, torch.tensor([[False, True]], dtype=torch.bool))


def test_tdmpc2_aux_loss_ignores_done_crossing_transitions() -> None:
    loss = _build_loss(horizon=1)
    loss._ensure_world_model(latent_dim=2)

    with torch.no_grad():
        loss.world_model.transition_net.weight.zero_()
        loss.world_model.transition_net.bias.zero_()
        loss.world_model.reward_net.weight.zero_()
        loss.world_model.reward_net.bias.zero_()
        loss.world_model.value_net.weight.zero_()
        loss.world_model.value_net.bias.zero_()

    policy_td = TensorDict(
        {
            "core": torch.tensor(
                [
                    [
                        [5.0, 5.0],
                        [0.0, 0.0],
                        [0.0, 0.0],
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
    shared_loss_data = TensorDict(
        {
            "policy_td": policy_td,
            "sampled_mb": sampled_mb,
        },
        batch_size=[],
    )

    context = cast(ComponentContext, SimpleNamespace())
    computed_loss, _, _ = loss.run_train(shared_loss_data, context, mb_idx=0)

    assert computed_loss.item() == pytest.approx(0.0, abs=1e-6)
    assert loss.loss_tracker["tdmpc2_valid_fraction"][-1] == pytest.approx(0.5, rel=1e-6)


def test_tdmpc2_aux_loss_load_state_dict_accepts_uninitialized_checkpoint() -> None:
    state = _build_loss().state_dict()
    reloaded = _build_loss()

    missing, unexpected = reloaded.load_state_dict(state, strict=True)

    assert missing == []
    assert unexpected == []
    assert reloaded.world_model is None
    assert reloaded.world_model_opt is None


def test_tdmpc2_aux_loss_load_state_dict_moves_optimizer_state_to_device(monkeypatch: pytest.MonkeyPatch) -> None:
    loss = _build_loss()
    loss._ensure_world_model(latent_dim=2)
    state = loss.state_dict()
    state["world_model_opt"]["state"] = {
        0: {
            "exp_avg": torch.ones(2),
            "exp_avg_sq": torch.full((2,), 2.0),
            "step": torch.tensor(1),
        }
    }

    captured: dict[str, object] = {}

    def _capture_load_state_dict(opt_state: dict[str, object]) -> None:
        captured["opt_state"] = opt_state

    monkeypatch.setattr(loss, "device", torch.device("meta"))
    monkeypatch.setattr(loss.world_model_opt, "load_state_dict", _capture_load_state_dict)

    loss.load_state_dict(state, strict=True)

    opt_state = cast(dict[str, object], captured["opt_state"])
    optimizer_tensors = cast(dict[str, torch.Tensor], opt_state["state"][0])
    assert optimizer_tensors["exp_avg"].device.type == "meta"
    assert optimizer_tensors["exp_avg_sq"].device.type == "meta"
    assert optimizer_tensors["step"].device.type == "meta"
