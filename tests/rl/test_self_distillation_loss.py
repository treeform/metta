from types import SimpleNamespace
from typing import Callable, cast

import pytest
import torch
from tensordict import TensorDict  # type: ignore[import-untyped]
from torchrl.data import Composite, UnboundedContinuous  # type: ignore[import-untyped]

from metta.agent.policy import Policy
from metta.rl.loss.self_distillation import SelfDistillationConfig, SelfDistillationLoss
from metta.rl.training import ComponentContext, TrainingEnvironment
from metta.rl.training.trajectory_isolation import TrajectoryIsolationSliceConfig
from metta.rl.utils import forward_policy_for_training
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


class _Registry:
    def __init__(self, policy: Policy) -> None:
        self._policy = policy

    def get(self, name: str) -> Policy:
        assert name == "learner0"
        return self._policy

    def get_config(self, name: str) -> SimpleNamespace:
        assert name == "learner0"
        policy_cls = type(self._policy)
        with_vibe = getattr(self._policy, "vibe_actor", None) is not None
        return SimpleNamespace(
            architecture=_Architecture(lambda policy_env_info: policy_cls(policy_env_info, with_vibe=with_vibe))
        )


class _Architecture:
    def __init__(self, builder: Callable[[PolicyEnvInterface], Policy]) -> None:
        self._builder = builder

    def make_policy(self, policy_env_info: PolicyEnvInterface) -> Policy:
        return self._builder(policy_env_info)


class _ToyPolicy(Policy):
    def __init__(self, policy_env_info: PolicyEnvInterface | None = None, *, with_vibe: bool = False) -> None:
        if policy_env_info is None:
            from mettagrid.config.mettagrid_config import MettaGridConfig  # noqa: PLC0415

            policy_env_info = PolicyEnvInterface.from_mg_cfg(MettaGridConfig())
        super().__init__(policy_env_info)
        self.encoder = torch.nn.Linear(1, 4, bias=False)
        self.actor = torch.nn.Linear(4, 3, bias=False)
        self.critic = torch.nn.Linear(4, 1, bias=False)
        self.vibe_actor = torch.nn.Linear(4, 2, bias=False) if with_vibe else None

    def forward(self, td: TensorDict, action: torch.Tensor | None = None) -> TensorDict:
        _ = action
        td = td.clone(False)
        env_obs = td["env_obs"].to(dtype=torch.float32).reshape(td.batch_size.numel(), 1)
        core = self.encoder(env_obs)
        td["logits"] = self.actor(core)
        td["values"] = self.critic(core).squeeze(-1)
        if self.vibe_actor is not None:
            td["vibe_logits"] = self.vibe_actor(core)
        return td

    def get_agent_experience_spec(self) -> Composite:
        return Composite(env_obs=UnboundedContinuous(shape=torch.Size([1]), dtype=torch.float32))

    def initialize_to_environment(self, policy_env_info, device: torch.device) -> None:
        _ = policy_env_info
        self.to(device)

    @property
    def device(self) -> torch.device:
        return next(self.parameters()).device

    def reset_memory(self) -> None:
        return None


class _NonDeepcopyable:
    def __deepcopy__(self, memo: dict[int, object]) -> object:
        _ = memo
        raise TypeError("cannot pickle 'Stream' object")


class _ToyPolicyWithStream(_ToyPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface | None = None, *, with_vibe: bool = False) -> None:
        super().__init__(policy_env_info, with_vibe=with_vibe)
        self.stream = _NonDeepcopyable()


def _build_minibatch(*, with_vibe: bool = False) -> TensorDict:
    data: dict[str, torch.Tensor] = {
        "env_obs": torch.tensor([[[0.0], [1.0]], [[2.0], [3.0]]], dtype=torch.float32),
        "actions": torch.tensor([[0, 1], [2, 0]], dtype=torch.int64),
    }
    if with_vibe:
        data["vibe_actions"] = torch.tensor([[1, 0], [0, 1]], dtype=torch.int64)
    return TensorDict(data, batch_size=[2, 2])


def _build_loss(
    *,
    with_vibe: bool = False,
    policy_cls: type[_ToyPolicy] = _ToyPolicy,
) -> tuple[SelfDistillationLoss, _ToyPolicy, ComponentContext]:
    policy = policy_cls(with_vibe=with_vibe)
    registry = _Registry(policy)
    trainer_cfg = SimpleNamespace()
    env = cast(TrainingEnvironment, SimpleNamespace())
    cfg = SelfDistillationConfig(
        ema_decay=0.5,
        action_loss_coef=1.0,
        value_loss_coef=1.0,
        temperature=1.0,
    )
    loss = cfg.create(registry, trainer_cfg, env, torch.device("cpu"), "self_distillation")
    context = cast(
        ComponentContext,
        SimpleNamespace(
            current_slice_cfg=TrajectoryIsolationSliceConfig(
                name="default",
                env_ratio=1.0,
                policies=["learner0"],
                primary_policy="learner0",
            ),
            policy_assets=registry,
        ),
    )
    loss.attach_context(context)
    return loss, policy, context


def _shared_loss_data(policy: _ToyPolicy, minibatch: TensorDict) -> TensorDict:
    policy_td = forward_policy_for_training(policy, minibatch, policy.get_agent_experience_spec())
    return TensorDict({"sampled_mb": minibatch, "policy_td": policy_td}, batch_size=[])


def test_self_distillation_loss_is_zero_when_teacher_matches_student() -> None:
    loss, policy, context = _build_loss(with_vibe=True)
    minibatch = _build_minibatch(with_vibe=True)

    computed_loss, _, _ = loss.run_train(
        _shared_loss_data(policy, minibatch),
        context,
        mb_idx=0,
    )

    assert computed_loss.item() == pytest.approx(0.0)
    assert loss.loss_tracker["sd_action_loss"][-1] == pytest.approx(0.0)
    assert loss.loss_tracker["sd_value_loss"][-1] == pytest.approx(0.0)
    assert loss.loss_tracker["sd_vibe_action_loss"][-1] == pytest.approx(0.0)


def test_self_distillation_loss_penalizes_policy_drift_and_updates_teacher() -> None:
    loss, policy, context = _build_loss()
    minibatch = _build_minibatch()

    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=0)
    loss.on_mb_end(context, mb_idx=0)
    assert loss.target_model is not None
    teacher_before = {name: tensor.detach().clone() for name, tensor in loss.target_model.state_dict().items()}

    with torch.no_grad():
        policy.actor.weight[0].add_(1.5)
        policy.critic.weight.sub_(0.75)

    computed_loss, _, _ = loss.run_train(
        _shared_loss_data(policy, minibatch),
        context,
        mb_idx=1,
    )
    loss.on_mb_end(context, mb_idx=1)

    assert computed_loss.item() > 0.0
    assert loss.loss_tracker["sd_action_loss"][-1] > 0.0
    assert loss.loss_tracker["sd_value_loss"][-1] > 0.0
    assert loss.target_model is not None

    distance_before = sum(
        (teacher_before[name] - policy.state_dict()[name]).abs().mean().item() for name in teacher_before
    )
    distance_after = sum(
        (loss.target_model.state_dict()[name] - policy.state_dict()[name]).abs().mean().item()
        for name in teacher_before
    )
    assert distance_after < distance_before


def test_self_distillation_updates_teacher_once_per_minibatch() -> None:
    loss, policy, context = _build_loss()
    minibatch = _build_minibatch()

    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=0)
    loss.on_mb_end(context, mb_idx=0)
    assert loss.target_model is not None
    teacher_before = {name: tensor.detach().clone() for name, tensor in loss.target_model.state_dict().items()}

    with torch.no_grad():
        policy.actor.weight[0].add_(1.5)
        policy.critic.weight.sub_(0.75)

    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=1)
    teacher_after_first_slice = {
        name: tensor.detach().clone() for name, tensor in loss.target_model.state_dict().items()
    }
    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=1)
    teacher_after_second_slice = {
        name: tensor.detach().clone() for name, tensor in loss.target_model.state_dict().items()
    }

    for name, tensor in teacher_before.items():
        torch.testing.assert_close(teacher_after_first_slice[name], tensor)
        torch.testing.assert_close(teacher_after_second_slice[name], tensor)

    loss.on_mb_end(context, mb_idx=1)

    distance_before = sum(
        (teacher_before[name] - policy.state_dict()[name]).abs().mean().item() for name in teacher_before
    )
    distance_after = sum(
        (loss.target_model.state_dict()[name] - policy.state_dict()[name]).abs().mean().item()
        for name in teacher_before
    )
    assert distance_after < distance_before


def test_self_distillation_on_mb_end_uses_cached_primary_policy_when_slice_clears() -> None:
    loss, policy, context = _build_loss()
    minibatch = _build_minibatch()

    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=0)
    assert loss.target_model is not None
    teacher_before = {name: tensor.detach().clone() for name, tensor in loss.target_model.state_dict().items()}

    with torch.no_grad():
        policy.actor.weight[0].add_(1.5)

    context.current_slice_cfg = None
    loss.on_mb_end(context, mb_idx=0)

    distance_before = sum(
        (teacher_before[name] - policy.state_dict()[name]).abs().mean().item() for name in teacher_before
    )
    distance_after = sum(
        (loss.target_model.state_dict()[name] - policy.state_dict()[name]).abs().mean().item()
        for name in teacher_before
    )
    assert distance_after < distance_before


def test_self_distillation_teacher_is_copied_in_eval_mode() -> None:
    loss, policy, context = _build_loss()

    policy.train()
    loss._ensure_target_model(context)

    assert loss.target_model is not None
    assert not loss.target_model.training


def test_self_distillation_teacher_clone_does_not_deepcopy_runtime_state() -> None:
    loss, _, context = _build_loss(policy_cls=_ToyPolicyWithStream)

    loss._ensure_target_model(context)

    assert loss.target_model is not None


def test_self_distillation_state_dict_round_trip_restores_teacher() -> None:
    loss, policy, context = _build_loss()
    minibatch = _build_minibatch()

    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=0)
    loss.on_mb_end(context, mb_idx=0)
    with torch.no_grad():
        policy.actor.weight.add_(0.25)
    loss.run_train(_shared_loss_data(policy, minibatch), context, mb_idx=1)
    loss.on_mb_end(context, mb_idx=1)
    assert loss.target_model is not None
    expected_state = {name: tensor.detach().clone() for name, tensor in loss.target_model.state_dict().items()}

    restored_loss, _, _ = _build_loss()
    restored_loss.load_state_dict(loss.state_dict(), strict=True)

    assert restored_loss.target_model is not None
    for name, tensor in expected_state.items():
        torch.testing.assert_close(restored_loss.target_model.state_dict()[name], tensor)
