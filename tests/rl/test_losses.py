"""Unit tests for the new loss infrastructure."""

from types import SimpleNamespace
from typing import Optional, cast

import numpy as np
import pytest
import torch
from glp.core.loss import Loss as PortableLoss
from glp.core.loss import LossConfig as PortableLossConfig
from glp.core.loss import LossScalars, LossTrainInput
from glp.ema import EMALoss as PortableEMALoss
from tensordict import TensorDict
from torchrl.data import Composite, UnboundedDiscrete

from metta.agent.components.actor import ActorHeadConfig
from metta.agent.policies.cnn_shared_critic import CnnSharedCriticConfig
from metta.agent.policies.default_future_attr_pred import DefaultFutureAttrPredConfig
from metta.agent.policies.vit_future_attr_pred import ViTFutureAttrPredConfig
from metta.agent.policy import DistributedDataParallel, DistributedPolicy, Policy
from metta.rl.loss.action_supervised import ActionSupervisedConfig
from metta.rl.loss.cmpo import CMPOConfig
from metta.rl.loss.eer_cloner import EERClonerConfig
from metta.rl.loss.ema import EMAConfig
from metta.rl.loss.loss import Loss, LossStepResult
from metta.rl.loss.stable_latent import StableLatentStateConfig
from metta.rl.training.trajectory_isolation import TrajectoryIsolationSliceConfig
from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

try:
    from gymnasium import spaces as gym_spaces
except ImportError:  # pragma: no cover - fallback for legacy gym installs
    from gym import spaces as gym_spaces  # type: ignore[no-redef]


class DummyPolicy(Policy):
    """Minimal policy implementation for exercising loss utilities."""

    def __init__(self, policy_env_info: PolicyEnvInterface | None = None) -> None:
        if policy_env_info is None:
            from mettagrid.config.mettagrid_config import MettaGridConfig  # noqa: PLC0415

            policy_env_info = PolicyEnvInterface.from_mg_cfg(MettaGridConfig())
        super().__init__(policy_env_info)
        self._linear = torch.nn.Linear(1, 1)

    def forward(self, td: TensorDict, action: torch.Tensor | None = None) -> TensorDict:  # noqa: D401
        td = td.clone(False)
        td["values"] = torch.zeros(td.batch_size.numel(), dtype=torch.float32)
        return td

    def get_agent_experience_spec(self) -> Composite:  # noqa: D401
        return Composite(values=UnboundedDiscrete(shape=torch.Size([]), dtype=torch.float32))

    def initialize_to_environment(self, policy_env_info, device: torch.device) -> None:  # noqa: D401
        return None

    @property
    def device(self) -> torch.device:  # noqa: D401
        return torch.device("cpu")

    @property
    def total_params(self) -> int:  # noqa: D401
        return sum(param.numel() for param in self.parameters())

    def reset_memory(self) -> None:  # noqa: D401
        return None

    def clip_weights(self) -> None:
        torch.nn.utils.clip_grad_norm_(self.parameters(), max_norm=1.0, error_if_nonfinite=False)


class DummyEMAPolicy(DummyPolicy):
    def forward(self, td: TensorDict, action: torch.Tensor | None = None) -> TensorDict:  # noqa: D401
        td = td.clone(False)
        td["EMA_pred_output_2"] = self._linear(td["obs"].to(dtype=torch.float32))
        return td

    def get_agent_experience_spec(self) -> Composite:  # noqa: D401
        return Composite(obs=UnboundedDiscrete(shape=torch.Size([1]), dtype=torch.float32))


class DummyLoss(Loss):
    """Loss subclass exposing the base-class helpers for testing."""

    def __init__(self, policy: DummyPolicy | None = None) -> None:
        policy = DummyPolicy() if policy is None else policy
        trainer_cfg = SimpleNamespace()
        env = SimpleNamespace()
        loss_cfg = SimpleNamespace()
        super().__init__(policy, trainer_cfg, env, torch.device("cpu"), "dummy", loss_cfg)

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        return {"values"}


class StructuredDummyLoss(DummyLoss):
    def run_train(
        self,
        shared_loss_data: TensorDict,
        context,
        mb_idx: int,
    ) -> LossStepResult:
        return LossStepResult(
            loss=torch.tensor(1.5, dtype=torch.float32),
            shared_td=shared_loss_data,
            metrics={"structured_loss": 1.5},
            stop_update_epoch=True,
        )


class PortableDummyConfig(PortableLossConfig):
    scale: float = 1.0


class CapturingPortableLoss(PortableLoss):
    __slots__ = ("last_step", "epoch_calls", "train_phase_end_calls", "running_mean")

    def __init__(self) -> None:
        super().__init__(device=torch.device("cpu"), cfg=PortableDummyConfig())
        self.last_step: LossTrainInput | None = None
        self.epoch_calls = 0
        self.train_phase_end_calls = 0
        self.running_mean = torch.ones(1, device=self.device)
        self.register_state_attr("running_mean")

    def run_train(self, step: LossTrainInput, context) -> LossStepResult:
        self.last_step = step
        step.shared_td["portable_token"] = torch.tensor(5.0, dtype=torch.float32)
        return LossStepResult(
            loss=torch.tensor(2.5, dtype=torch.float32),
            shared_td=step.shared_td,
            metrics={"portable_metric": float(step.scalars.agent_step)},
            stop_update_epoch=True,
        )

    def run_rollout_preprocess(self, td: TensorDict, context) -> None:
        td["portable_pre"] = torch.tensor(1, dtype=torch.int64)

    def run_rollout_postprocess(self, td: TensorDict, context) -> None:
        td["portable_post"] = torch.tensor(1, dtype=torch.int64)

    def on_epoch_start(self, context=None) -> None:
        self.epoch_calls += 1

    def on_train_phase_end(self, context=None) -> None:
        self.train_phase_end_calls += 1


class PortableBridgeLoss(DummyLoss):
    __slots__ = ("portable_delegate",)

    def __init__(self) -> None:
        super().__init__()
        self.portable_delegate = self.attach_portable_loss(CapturingPortableLoss())


def _portable_bridge_context(*, epoch: int = 7, agent_step: int = 11) -> SimpleNamespace:
    return SimpleNamespace(epoch=epoch, agent_step=agent_step, current_slice_cfg=None, loss_run_gates={})


def _portable_bridge_shared_td() -> TensorDict:
    sampled_mb = TensorDict({"returns": torch.ones(1, 2, dtype=torch.float32)}, batch_size=[1, 2])
    policy_td = TensorDict({"values": torch.zeros(1, 2, dtype=torch.float32)}, batch_size=[1, 2])
    return TensorDict(
        {
            "sampled_mb": sampled_mb,
            "policy_td": policy_td,
            "indices": torch.tensor([[1, 2]], dtype=torch.int64),
            "advantages": torch.tensor([[0.25, 0.75]], dtype=torch.float32),
        },
        batch_size=[],
    )


def _ema_bridge_context(policy) -> SimpleNamespace:
    return SimpleNamespace(
        epoch=0,
        agent_step=0,
        loss_run_gates={},
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["learner0"]),
        policy_assets={"learner0": policy},
    )


def _ema_bridge_shared_td(policy: DummyEMAPolicy) -> TensorDict:
    flat_policy_td = TensorDict({"obs": torch.tensor([[1.0], [2.0]], dtype=torch.float32)}, batch_size=[2])
    flat_policy_td = policy(flat_policy_td)
    return TensorDict(
        {
            "sampled_mb": TensorDict({}, batch_size=[1, 2]),
            "policy_td": flat_policy_td.reshape(1, 2),
        },
        batch_size=[],
    )


def test_loss_stats_average_values() -> None:
    loss = DummyLoss()
    loss.loss_tracker["policy_loss"].extend([1.0, 3.0])
    loss.loss_tracker["value_loss"].extend([2.0, 4.0, 6.0])

    stats = loss.stats()

    assert stats["policy_loss"] == 2.0
    assert stats["value_loss"] == 4.0


def test_zero_loss_tracker_clears_values() -> None:
    loss = DummyLoss()
    loss.loss_tracker["entropy"].extend([0.1, 0.2])

    loss.zero_loss_tracker()

    assert all(len(values) == 0 for values in loss.loss_tracker.values())


def test_train_normalizes_structured_loss_step_result() -> None:
    loss = StructuredDummyLoss()
    shared = TensorDict({}, batch_size=[])

    value, out_td, stop = loss.train(shared, SimpleNamespace(loss_run_gates={}), 0)

    assert value.item() == pytest.approx(1.5)
    assert out_td is shared
    assert stop is True
    assert loss.loss_tracker["structured_loss"][-1] == pytest.approx(1.5)


def test_portable_bridge_builds_loss_train_input_and_merges_shared_td() -> None:
    loss = PortableBridgeLoss()
    shared = _portable_bridge_shared_td()
    context = _portable_bridge_context(epoch=7, agent_step=11)

    value, out_td, stop = loss.train(shared, context, 3)

    step = loss.portable_delegate.last_step
    assert step is not None
    assert step.train_td is shared["policy_td"]
    assert step.minibatch_td is shared["sampled_mb"]
    assert step.indices is shared["indices"]
    assert "sampled_mb" not in step.shared_td.keys()
    assert "policy_td" not in step.shared_td.keys()
    assert "indices" not in step.shared_td.keys()
    assert torch.equal(step.shared_td["advantages"], shared["advantages"])
    assert step.scalars == LossScalars(epoch=7, agent_step=11, mb_idx=3)
    assert value.item() == pytest.approx(2.5)
    assert stop is True
    assert torch.equal(out_td["indices"], shared["indices"])
    assert torch.equal(out_td["advantages"], shared["advantages"])
    assert out_td["portable_token"].item() == pytest.approx(5.0)
    assert loss.loss_tracker["portable_metric"][-1] == pytest.approx(11.0)
    assert loss.portable_delegate.policy is loss.policy


def test_portable_bridge_delegates_hooks_and_replay_attachment() -> None:
    loss = PortableBridgeLoss()
    replay = SimpleNamespace(update=lambda indices, data: None)
    td = TensorDict({}, batch_size=[])
    context = _portable_bridge_context(epoch=2, agent_step=4)

    loss.attach_replay_buffer(replay)
    loss.on_epoch_start(context)
    loss.run_rollout_preprocess(td, context)
    loss.run_rollout_postprocess(td, context)
    loss.on_train_phase_end(context)

    assert loss.portable_delegate.replay is replay
    assert loss.portable_delegate.epoch_calls == 1
    assert loss.portable_delegate.train_phase_end_calls == 1
    assert td["portable_pre"].item() == 1
    assert td["portable_post"].item() == 1


def test_portable_bridge_round_trips_portable_state_dict() -> None:
    loss = PortableBridgeLoss()
    loss.portable_delegate.running_mean.fill_(42.0)

    state = loss.state_dict()

    assert "_portable_loss_state" in state
    restored = PortableBridgeLoss()
    restored.load_state_dict(state)
    assert torch.equal(restored.portable_delegate.running_mean, torch.tensor([42.0]))


def test_ema_target_clone_uses_wrapped_policy_module(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_ddp_init(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        object.__setattr__(self, "module", kwargs["module"])

    monkeypatch.setattr(DistributedDataParallel, "__init__", fake_ddp_init)
    source_policy = DummyEMAPolicy()
    with torch.no_grad():
        source_policy._linear.weight.fill_(2.0)
    wrapped_policy = DistributedPolicy(source_policy, torch.device("cpu"))
    loss = EMAConfig().create(source_policy, SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "ema")
    context = _ema_bridge_context(wrapped_policy)

    value, _, stop = loss.train(_ema_bridge_shared_td(source_policy), context, 0)

    portable_loss = cast(PortableEMALoss, loss._portable_loss)
    assert value.item() == pytest.approx(0.0)
    assert stop is False
    assert portable_loss.policy is source_policy
    assert isinstance(portable_loss.target_model, DummyEMAPolicy)
    assert portable_loss.target_model is not source_policy
    assert loss.loss_tracker["EMA_mse_loss"][-1] == pytest.approx(0.0)
    for source_param, cloned_param in zip(
        source_policy.parameters(),
        portable_loss.target_model.parameters(),
        strict=True,
    ):
        assert torch.allclose(source_param, cloned_param)


def test_ema_adapter_round_trips_portable_target_state(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_ddp_init(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        object.__setattr__(self, "module", kwargs["module"])

    monkeypatch.setattr(DistributedDataParallel, "__init__", fake_ddp_init)
    source_policy = DummyEMAPolicy()
    with torch.no_grad():
        source_policy._linear.weight.fill_(2.0)
    wrapped_policy = DistributedPolicy(source_policy, torch.device("cpu"))

    loss = EMAConfig(decay=0.5).create(source_policy, SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "ema")
    context = _ema_bridge_context(wrapped_policy)
    loss.train(_ema_bridge_shared_td(source_policy), context, 0)

    with torch.no_grad():
        source_policy._linear.weight.fill_(4.0)

    loss.train(_ema_bridge_shared_td(source_policy), context, 1)
    portable_loss = cast(PortableEMALoss, loss._portable_loss)
    state = loss.state_dict()

    restored_source = DummyEMAPolicy()
    restored_wrapped = DistributedPolicy(restored_source, torch.device("cpu"))
    restored = EMAConfig(decay=0.5).create(
        restored_source,
        SimpleNamespace(),
        SimpleNamespace(),
        torch.device("cpu"),
        "ema",
    )
    restored.attach_context(_ema_bridge_context(restored_wrapped))
    restored.load_state_dict(state, strict=False)

    restored_portable_loss = cast(PortableEMALoss, restored._portable_loss)
    assert "_portable_loss_state" in state
    assert portable_loss.target_model is not None
    assert restored_portable_loss.target_model is not None
    for source_param, restored_param in zip(
        portable_loss.target_model.parameters(),
        restored_portable_loss.target_model.parameters(),
        strict=True,
    ):
        assert torch.allclose(source_param, restored_param)


@pytest.fixture
def stable_latent_loss() -> Loss:
    cfg = StableLatentStateConfig(target_key="core", loss_coef=1.0)
    return cfg.create(DummyPolicy(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "stable")


def _build_shared_td(latent: torch.Tensor, dones: torch.Tensor | None = None) -> TensorDict:
    """Helper to construct shared loss data structures."""
    segments, horizon, _ = latent.shape
    policy_td = TensorDict({"core": latent}, batch_size=[segments, horizon])
    mb_content: dict[str, torch.Tensor] = {}
    if dones is None:
        dones = torch.zeros(segments, horizon, 1, dtype=torch.bool)
    if dones.dim() == 2:
        dones = dones.unsqueeze(-1)
    mb_content["dones"] = dones
    minibatch = TensorDict(mb_content, batch_size=[segments, horizon])
    return TensorDict({"policy_td": policy_td, "sampled_mb": minibatch}, batch_size=[])


def _policy_env_info_stub(
    *,
    action_names: list[str] | None = None,
    vibe_action_names: list[str] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        action_names=action_names or ["noop", "a", "b", "c", "d"],
        vibe_action_names=vibe_action_names or [],
    )


def test_stable_latent_state_loss_basic_penalty(stable_latent_loss: Loss) -> None:
    time_axis = torch.arange(4, dtype=torch.float32).view(1, 4, 1)
    latent = time_axis.repeat(2, 1, 3)
    shared = _build_shared_td(latent)

    value, *_ = stable_latent_loss.run_train(shared, SimpleNamespace(epoch=0), 0)

    assert value.item() == pytest.approx(1.0, rel=1e-5)
    assert stable_latent_loss.loss_tracker["stable_latent_loss"][-1] == pytest.approx(1.0, rel=1e-5)
    expected_delta = torch.sqrt(torch.tensor(3.0)).item()
    assert stable_latent_loss.loss_tracker["stable_latent_delta_l2"][-1] == pytest.approx(expected_delta, rel=1e-5)


def test_stable_latent_masks_episode_boundaries(stable_latent_loss: Loss) -> None:
    latent = torch.tensor(
        [
            [
                [0.0, 0.0],
                [1.0, 1.0],
                [10.0, 10.0],
                [11.0, 11.0],
            ]
        ],
        dtype=torch.float32,
    )
    dones = torch.tensor([[0, 1, 0, 0]], dtype=torch.bool)

    shared = _build_shared_td(latent, dones=dones)

    value, *_ = stable_latent_loss.run_train(shared, SimpleNamespace(epoch=0), 0)

    assert value.item() == pytest.approx(1.0, rel=1e-5)
    # Delta magnitude should ignore the large jump over the done boundary (sqrt(2) average).
    expected_delta = torch.sqrt(torch.tensor(2.0)).item()
    assert stable_latent_loss.loss_tracker["stable_latent_delta_l2"][-1] == pytest.approx(expected_delta, rel=1e-5)


def test_cmpo_state_dict_save_and_load() -> None:
    """Test that CMPO properly saves and loads its state."""
    cfg = CMPOConfig()
    env = SimpleNamespace(
        single_action_space=gym_spaces.Discrete(6),
        single_observation_space=gym_spaces.Box(low=0, high=255, shape=(4, 4, 3), dtype=np.uint8),
    )
    trainer_cfg = SimpleNamespace(
        total_timesteps=1024,
        batch_size=64,
        advantage=SimpleNamespace(gamma=0.99, gae_lambda=0.95, vtrace_rho_clip=1.0, vtrace_c_clip=1.0),
    )

    # Create first instance and modify its state
    cmpo1 = cfg.create(DummyPolicy(), trainer_cfg, env, torch.device("cpu"), "cmpo1")
    assert cmpo1.obs_shape == (4, 4, 3)
    assert cmpo1.obs_dim == 48
    assert cmpo1.action_dim == 6
    assert cmpo1.prior_model is None
    cmpo1.burn_in_steps_iter = 42

    # Modify world model weights
    with torch.no_grad():
        for param in cmpo1.world_model.parameters():
            param.fill_(1.5)

    # Add some transitions to the buffer
    cmpo1.transition_buffer.add_batch(
        states=torch.randn(10, cmpo1.obs_dim),
        actions_enc=torch.randn(10, cmpo1.action_dim),
        rewards=torch.randn(10),
        next_states=torch.randn(10, cmpo1.obs_dim),
    )

    # Save state
    state = cmpo1.state_dict()

    # Create second instance
    cmpo2 = cfg.create(DummyPolicy(), trainer_cfg, env, torch.device("cpu"), "cmpo2")
    assert cmpo2.obs_shape == (4, 4, 3)
    assert cmpo2.obs_dim == 48
    assert cmpo2.action_dim == 6
    assert cmpo2.prior_model is None
    assert cmpo2.burn_in_steps_iter == 0
    assert len(cmpo2.transition_buffer) == 0

    # Load state
    cmpo2.load_state_dict(state, strict=False)

    # Verify state was restored
    assert cmpo2.burn_in_steps_iter == 42
    assert len(cmpo2.transition_buffer) == 10

    # Verify world model weights were restored
    for p1, p2 in zip(cmpo1.world_model.parameters(), cmpo2.world_model.parameters(), strict=True):
        assert torch.allclose(p1, p2)


def test_cmpo_state_dict_with_prior_model() -> None:
    """Test that CMPO saves and loads prior model state when enabled."""
    cfg = CMPOConfig(prior_ema_decay=0.99)
    env = SimpleNamespace(
        single_action_space=gym_spaces.Discrete(6),
        single_observation_space=gym_spaces.Box(low=0, high=255, shape=(4, 4, 3), dtype=np.uint8),
    )
    trainer_cfg = SimpleNamespace(
        total_timesteps=1024,
        batch_size=64,
        advantage=SimpleNamespace(gamma=0.99, gae_lambda=0.95, vtrace_rho_clip=1.0, vtrace_c_clip=1.0),
    )

    # Create first instance with prior model
    cmpo1 = cfg.create(DummyPolicy(), trainer_cfg, env, torch.device("cpu"), "cmpo1")
    cmpo1.attach_context(
        SimpleNamespace(
            current_slice_cfg=TrajectoryIsolationSliceConfig(
                name="ppo",
                env_ratio=1.0,
                policies=["learner0"],
            ),
            policy_assets={"learner0": cmpo1.policy_assets},
        )
    )
    cmpo1._ensure_policy_state()
    assert cmpo1.prior_model is not None

    # Modify prior model weights to be different
    with torch.no_grad():
        for param in cmpo1.prior_model.parameters():
            param.fill_(2.5)

    # Save state
    state = cmpo1.state_dict()
    assert "prior_model" in state

    # Create second instance and load state
    cmpo2 = cfg.create(DummyPolicy(), trainer_cfg, env, torch.device("cpu"), "cmpo2")
    cmpo2.attach_context(
        SimpleNamespace(
            current_slice_cfg=TrajectoryIsolationSliceConfig(
                name="ppo",
                env_ratio=1.0,
                policies=["learner0"],
            ),
            policy_assets={"learner0": cmpo2.policy_assets},
        )
    )
    cmpo2._ensure_policy_state()
    cmpo2.load_state_dict(state, strict=False)

    # Verify prior model weights were restored
    for p1, p2 in zip(cmpo1.prior_model.parameters(), cmpo2.prior_model.parameters(), strict=True):
        assert torch.allclose(p1, p2)


def test_action_supervised_skips_invalid_teacher_labels_in_rollout_and_train() -> None:
    cfg = ActionSupervisedConfig(action_loss_coef=1.0, teacher_led_proportion=1.0)
    env = SimpleNamespace(
        total_parallel_agents=3,
        single_action_space=gym_spaces.Discrete(5),
        policy_env_info=_policy_env_info_stub(
            action_names=["noop", "a", "b", "c", "d"],
            vibe_action_names=["change_vibe_default", "change_vibe_junction"],
        ),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "action_supervised")

    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )
    full_log_probs = torch.tensor(
        [
            [-9.0, -1.0, -2.0, -3.0, -4.0],
            [-8.0, -7.0, -6.0, -5.0, -4.0],
            [-0.5, -1.5, -2.5, -3.5, -4.5],
        ],
        dtype=torch.float32,
    )
    vibe_full_log_probs = torch.tensor(
        [
            [-0.1, -0.2],
            [-0.3, -0.4],
            [-0.5, -0.6],
        ],
        dtype=torch.float32,
    )
    student_td = TensorDict(
        {
            "teacher_actions": torch.tensor([1, 99, 6], dtype=torch.long),
            "actions": torch.tensor([0, 0, 0], dtype=torch.int32),
            "vibe_actions": torch.tensor([0, 0, 0], dtype=torch.int32),
            "full_log_probs": full_log_probs,
            "vibe_full_log_probs": vibe_full_log_probs,
            "act_log_prob": torch.tensor([9.0, 8.0, 7.0], dtype=torch.float32),
            "vibe_act_log_prob": torch.tensor([6.0, 5.0, 4.0], dtype=torch.float32),
        },
        batch_size=[3],
    )
    rollout_td = TensorDict({"primary": student_td}, batch_size=[])

    loss.run_rollout_preprocess(rollout_td, context)
    loss.run_rollout_postprocess(rollout_td, context)

    np.testing.assert_array_equal(student_td["actions"].cpu().numpy(), np.array([1, 0, 0], dtype=np.int32))
    np.testing.assert_array_equal(student_td["vibe_actions"].cpu().numpy(), np.array([0, 0, 1], dtype=np.int32))
    np.testing.assert_array_equal(student_td["teacher_mask"].cpu().numpy(), np.array([True, False, True]))
    np.testing.assert_allclose(student_td["act_log_prob"].cpu().numpy(), np.array([-1.0, 8.0, -0.5]))
    np.testing.assert_allclose(student_td["vibe_act_log_prob"].cpu().numpy(), np.array([-0.1, 5.0, -0.6]))

    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict(
                {"teacher_actions": torch.tensor([[1, 99, 6]], dtype=torch.long)},
                batch_size=[1, 3],
            ),
            "policy_td": TensorDict(
                {
                    "full_log_probs": torch.zeros(1, 3, 5, dtype=torch.float32),
                    "vibe_full_log_probs": torch.zeros(1, 3, 2, dtype=torch.float32),
                },
                batch_size=[1, 3],
            ),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)


def test_action_supervised_allows_envs_without_vibe_actions() -> None:
    cfg = ActionSupervisedConfig(action_loss_coef=1.0, teacher_led_proportion=1.0)
    env = SimpleNamespace(
        total_parallel_agents=3,
        single_action_space=gym_spaces.Discrete(5),
        policy_env_info=_policy_env_info_stub(vibe_action_names=[]),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "action_supervised")
    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )

    student_td = TensorDict(
        {
            "teacher_actions": torch.tensor([1, 99, 2], dtype=torch.long),
            "actions": torch.tensor([0, 0, 0], dtype=torch.int32),
            "full_log_probs": torch.zeros(3, 5, dtype=torch.float32),
            "act_log_prob": torch.zeros(3, dtype=torch.float32),
        },
        batch_size=[3],
    )
    rollout_td = TensorDict({"primary": student_td}, batch_size=[])
    loss.run_rollout_preprocess(rollout_td, context)
    loss.run_rollout_postprocess(rollout_td, context)

    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict(
                {"teacher_actions": torch.tensor([[1, 99, 2]], dtype=torch.long)},
                batch_size=[1, 3],
            ),
            "policy_td": TensorDict(
                {"full_log_probs": torch.zeros(1, 3, 5, dtype=torch.float32)},
                batch_size=[1, 3],
            ),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)


def test_eer_cloner_skips_invalid_teacher_labels_in_train() -> None:
    cfg = EERClonerConfig(action_loss_coef=1.0, r_lambda=0.0)
    env = SimpleNamespace(
        total_parallel_agents=3,
        single_action_space=gym_spaces.Discrete(5),
        policy_env_info=_policy_env_info_stub(),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "eer_cloner")

    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )
    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict(
                {"teacher_actions": torch.tensor([[0, 77, 1]], dtype=torch.long)},
                batch_size=[1, 3],
            ),
            "policy_td": TensorDict({"full_log_probs": torch.zeros(1, 3, 5, dtype=torch.float32)}, batch_size=[1, 3]),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)


def test_action_supervised_decodes_split_teacher_labels_into_core_and_vibe() -> None:
    cfg = ActionSupervisedConfig(action_loss_coef=1.0, teacher_led_proportion=1.0)
    env = SimpleNamespace(
        total_parallel_agents=3,
        single_action_space=gym_spaces.Discrete(3),
        policy_env_info=_policy_env_info_stub(
            action_names=["noop", "move_north", "move_south"],
            vibe_action_names=["change_vibe_default", "change_vibe_junction"],
        ),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "action_supervised_split")
    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )

    student_td = TensorDict(
        {
            "teacher_actions": torch.tensor([1, 3, 4], dtype=torch.long),
            "actions": torch.tensor([0, 0, 0], dtype=torch.int32),
            "vibe_actions": torch.tensor([0, 0, 0], dtype=torch.int32),
            "full_log_probs": torch.zeros(3, 3, dtype=torch.float32),
            "vibe_full_log_probs": torch.zeros(3, 2, dtype=torch.float32),
            "act_log_prob": torch.zeros(3, dtype=torch.float32),
            "vibe_act_log_prob": torch.zeros(3, dtype=torch.float32),
        },
        batch_size=[3],
    )
    rollout_td = TensorDict({"primary": student_td}, batch_size=[])
    loss.run_rollout_preprocess(rollout_td, context)
    loss.run_rollout_postprocess(rollout_td, context)

    np.testing.assert_array_equal(student_td["actions"].cpu().numpy(), np.array([1, 0, 0], dtype=np.int32))
    np.testing.assert_array_equal(student_td["vibe_actions"].cpu().numpy(), np.array([0, 0, 1], dtype=np.int32))

    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict(
                {"teacher_actions": torch.tensor([[1, 3, 4]], dtype=torch.long)},
                batch_size=[1, 3],
            ),
            "policy_td": TensorDict(
                {
                    "full_log_probs": torch.zeros(1, 3, 3, dtype=torch.float32),
                    "vibe_full_log_probs": torch.zeros(1, 3, 2, dtype=torch.float32),
                },
                batch_size=[1, 3],
            ),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)
    assert loss.loss_tracker["supervised_action_label_valid_frac"][-1] == pytest.approx(1.0)
    assert loss.loss_tracker["supervised_vibe_action_label_valid_frac"][-1] == pytest.approx(2.0 / 3.0)


def test_action_supervised_noops_vibes_when_policy_has_no_vibe_outputs() -> None:
    cfg = ActionSupervisedConfig(action_loss_coef=1.0, teacher_led_proportion=1.0)
    env = SimpleNamespace(
        total_parallel_agents=1,
        single_action_space=gym_spaces.Discrete(3),
        policy_env_info=_policy_env_info_stub(
            action_names=["noop", "move_north", "move_south"],
            vibe_action_names=["change_vibe_default", "change_vibe_junction"],
        ),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "action_supervised_split")
    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )

    student_td = TensorDict(
        {
            "teacher_actions": torch.tensor([3], dtype=torch.long),
            "actions": torch.tensor([2], dtype=torch.int32),
            "full_log_probs": torch.zeros(1, 3, dtype=torch.float32),
            "act_log_prob": torch.zeros(1, dtype=torch.float32),
        },
        batch_size=[1],
    )
    rollout_td = TensorDict({"primary": student_td}, batch_size=[])
    loss.run_rollout_preprocess(rollout_td, context)
    loss.run_rollout_postprocess(rollout_td, context)

    np.testing.assert_array_equal(student_td["actions"].cpu().numpy(), np.array([0], dtype=np.int32))

    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict(
                {"teacher_actions": torch.tensor([[3]], dtype=torch.long)},
                batch_size=[1, 1],
            ),
            "policy_td": TensorDict(
                {"full_log_probs": torch.zeros(1, 1, 3, dtype=torch.float32)},
                batch_size=[1, 1],
            ),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)
    assert loss.loss_tracker["supervised_vibe_action_loss"][-1] == pytest.approx(0.0)
    assert loss.loss_tracker["supervised_vibe_action_label_valid_frac"][-1] == pytest.approx(0.0)


def test_action_supervised_preserves_full_teacher_labels_for_vibe_training() -> None:
    cfg = ActionSupervisedConfig(action_loss_coef=1.0, teacher_led_proportion=1.0)
    env = SimpleNamespace(
        total_parallel_agents=1,
        single_action_space=gym_spaces.Discrete(3),
        policy_env_info=_policy_env_info_stub(
            action_names=["noop", "move_north", "move_south"],
            vibe_action_names=["change_vibe_default", "change_vibe_junction"],
        ),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "action_supervised_split")
    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )

    full_teacher_action = torch.tensor([4], dtype=torch.long)
    student_td = TensorDict(
        {
            "teacher_actions": full_teacher_action.clone(),
            "actions": torch.tensor([0], dtype=torch.int32),
            "vibe_actions": torch.tensor([0], dtype=torch.int32),
            "full_log_probs": torch.zeros(1, 3, dtype=torch.float32),
            "vibe_full_log_probs": torch.zeros(1, 2, dtype=torch.float32),
            "act_log_prob": torch.zeros(1, dtype=torch.float32),
            "vibe_act_log_prob": torch.zeros(1, dtype=torch.float32),
        },
        batch_size=[1],
    )
    rollout_td = TensorDict({"primary": student_td}, batch_size=[])
    loss.run_rollout_preprocess(rollout_td, context)
    loss.run_rollout_postprocess(rollout_td, context)

    assert int(student_td["teacher_actions"].item()) == 4
    np.testing.assert_array_equal(student_td["actions"].cpu().numpy(), np.array([0], dtype=np.int32))
    np.testing.assert_array_equal(student_td["vibe_actions"].cpu().numpy(), np.array([1], dtype=np.int32))

    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict(
                {"teacher_actions": student_td["teacher_actions"].reshape(1, 1)},
                batch_size=[1, 1],
            ),
            "policy_td": TensorDict(
                {
                    "full_log_probs": torch.zeros(1, 1, 3, dtype=torch.float32),
                    "vibe_full_log_probs": torch.zeros(1, 1, 2, dtype=torch.float32),
                },
                batch_size=[1, 1],
            ),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)
    assert loss.loss_tracker["supervised_action_label_valid_frac"][-1] == pytest.approx(1.0)
    assert loss.loss_tracker["supervised_vibe_action_label_valid_frac"][-1] == pytest.approx(1.0)


def test_action_supervised_treats_transport_encoded_teacher_labels_as_invalid() -> None:
    cfg = ActionSupervisedConfig(action_loss_coef=1.0, teacher_led_proportion=1.0)
    env = SimpleNamespace(
        total_parallel_agents=2,
        single_action_space=gym_spaces.Discrete(3),
        policy_env_info=_policy_env_info_stub(
            action_names=["noop", "move_north", "move_south"],
            vibe_action_names=["change_vibe_default", "change_vibe_junction"],
        ),
    )
    loss = cfg.create(DummyPolicy(), SimpleNamespace(), env, torch.device("cpu"), "action_supervised_split")
    context = SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(name="default", env_ratio=1.0, policies=["primary"])
    )

    # Label 4 is a valid full-id vibe label (change_vibe_junction), while 8 is a transport-encoded id.
    teacher_actions = torch.tensor([4, 8], dtype=torch.long)
    student_td = TensorDict(
        {
            "teacher_actions": teacher_actions.clone(),
            "actions": torch.tensor([0, 0], dtype=torch.int32),
            "vibe_actions": torch.tensor([0, 0], dtype=torch.int32),
            "full_log_probs": torch.zeros(2, 3, dtype=torch.float32),
            "vibe_full_log_probs": torch.zeros(2, 2, dtype=torch.float32),
            "act_log_prob": torch.zeros(2, dtype=torch.float32),
            "vibe_act_log_prob": torch.zeros(2, dtype=torch.float32),
        },
        batch_size=[2],
    )
    rollout_td = TensorDict({"primary": student_td}, batch_size=[])
    loss.run_rollout_preprocess(rollout_td, context)
    loss.run_rollout_postprocess(rollout_td, context)

    np.testing.assert_array_equal(student_td["actions"].cpu().numpy(), np.array([0, 0], dtype=np.int32))
    np.testing.assert_array_equal(student_td["vibe_actions"].cpu().numpy(), np.array([1, 0], dtype=np.int32))

    shared_loss_data = TensorDict(
        {
            "sampled_mb": TensorDict({"teacher_actions": teacher_actions.reshape(1, 2)}, batch_size=[1, 2]),
            "policy_td": TensorDict(
                {
                    "full_log_probs": torch.zeros(1, 2, 3, dtype=torch.float32),
                    "vibe_full_log_probs": torch.zeros(1, 2, 2, dtype=torch.float32),
                },
                batch_size=[1, 2],
            ),
        },
        batch_size=[],
    )
    train_loss, _, _ = loss.run_train(shared_loss_data, context, 0)
    assert torch.isfinite(train_loss)
    assert loss.loss_tracker["supervised_action_label_valid_frac"][-1] == pytest.approx(0.5)
    assert loss.loss_tracker["supervised_vibe_action_label_valid_frac"][-1] == pytest.approx(0.5)


def test_cnn_shared_critic_auto_wires_vibe_head_in_split_action_env() -> None:
    env_info = _split_action_env_info(vibe_action_names=["change_vibe_default", "change_vibe_junction"])
    cfg = CnnSharedCriticConfig()
    cfg.make_policy(env_info)

    assert cfg.action_probs_config.vibe_in_key == "vibe_logits"
    vibe_components = [
        component
        for component in cfg.components
        if isinstance(component, ActorHeadConfig) and component.action_space == "vibe"
    ]
    assert len(vibe_components) == 1
    assert any(
        isinstance(component, ActorHeadConfig)
        and component.action_space == "vibe"
        and component.out_key == "vibe_logits"
        for component in cfg.components
    )


def _split_action_env_info(vibe_action_names: list[str]) -> PolicyEnvInterface:
    return PolicyEnvInterface(
        obs_features=[ObservationFeatureSpec(id=0, name="agent:group", normalization=10.0)],
        tags=["agent"],
        action_names=["noop", "move_north", "move_south"],
        vibe_action_names=vibe_action_names,
        num_agents=1,
        observation_shape=(200, 3),
        egocentric_shape=(11, 11),
    )


def test_cnn_shared_critic_without_vibes_omits_vibe_head() -> None:
    env_info = _split_action_env_info(vibe_action_names=[])
    cfg = CnnSharedCriticConfig()
    cfg.make_policy(env_info)

    assert cfg.action_probs_config.vibe_in_key is None
    assert not any(
        isinstance(component, ActorHeadConfig) and component.action_space == "vibe" for component in cfg.components
    )


def test_vit_future_attr_pred_auto_wires_vibe_head_in_split_action_env() -> None:
    env_info = _split_action_env_info(vibe_action_names=["change_vibe_default", "change_vibe_junction"])
    cfg = ViTFutureAttrPredConfig()
    cfg.make_policy(env_info)

    assert cfg.action_probs_config.vibe_in_key == "vibe_logits"
    assert any(
        isinstance(component, ActorHeadConfig)
        and component.action_space == "vibe"
        and component.out_key == "vibe_logits"
        for component in cfg.components
    )


def test_vit_future_attr_pred_without_vibes_omits_vibe_head() -> None:
    env_info = _split_action_env_info(vibe_action_names=[])
    cfg = ViTFutureAttrPredConfig()
    cfg.make_policy(env_info)

    assert cfg.action_probs_config.vibe_in_key is None
    assert not any(
        isinstance(component, ActorHeadConfig) and component.action_space == "vibe" for component in cfg.components
    )


def test_default_future_attr_pred_auto_wires_vibe_head_in_split_action_env() -> None:
    env_info = _split_action_env_info(vibe_action_names=["change_vibe_default", "change_vibe_junction"])
    cfg = DefaultFutureAttrPredConfig()
    cfg.make_policy(env_info)

    assert cfg.action_probs_config.vibe_in_key == "vibe_logits"
    assert any(
        isinstance(component, ActorHeadConfig)
        and component.action_space == "vibe"
        and component.out_key == "vibe_logits"
        for component in cfg.components
    )
    assert any(getattr(component, "out_key", None) == "future_attr_pred" for component in cfg.components)


def test_default_future_attr_pred_without_vibes_omits_vibe_head() -> None:
    env_info = _split_action_env_info(vibe_action_names=[])
    cfg = DefaultFutureAttrPredConfig()
    cfg.make_policy(env_info)

    assert cfg.action_probs_config.vibe_in_key is None
    assert not any(
        isinstance(component, ActorHeadConfig) and component.action_space == "vibe" for component in cfg.components
    )
    assert any(getattr(component, "out_key", None) == "future_attr_pred" for component in cfg.components)
