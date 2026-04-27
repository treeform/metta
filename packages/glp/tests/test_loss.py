import pytest
import torch
from glp.core.loss import Loss, LossConfig, LossScalars, LossStepResult, LossTrainInput
from glp.core.protocols import PolicyProvider, ReplayBuffer
from tensordict import TensorDict


class SimpleLossConfig(LossConfig):
    scale: float = 1.0


class FakeContext:
    def __init__(
        self,
        *,
        epoch: int = 0,
        agent_step: int = 0,
        policy_assets: PolicyProvider | None = None,
    ) -> None:
        self.epoch = epoch
        self.agent_step = agent_step
        self.policy_assets = policy_assets or _FakePolicyProvider()


class _FakePolicyProvider:
    def get(self, name: str):
        return None


class FakeReplayBuffer:
    def __init__(self) -> None:
        self.buffer = TensorDict({"values": torch.arange(3)}, batch_size=[3])

    def update(self, indices: torch.Tensor, data: TensorDict) -> None:
        del indices, data


class ZeroLoss(Loss):
    __slots__ = ()

    def run_train(self, step: LossTrainInput, context: FakeContext) -> LossStepResult:
        return LossStepResult(loss=torch.zeros((), device=self.device), shared_td=step.shared_td)


class StatefulLoss(ZeroLoss):
    __slots__ = ("running_mean",)

    def __init__(self, *, device: torch.device, cfg: SimpleLossConfig):
        super().__init__(device=device, cfg=cfg)
        self.running_mean = torch.ones(1, device=device)
        self.register_state_attr("running_mean")


def _make_loss(loss_cls: type[Loss] = ZeroLoss) -> Loss:
    return loss_cls(device=torch.device("cpu"), cfg=SimpleLossConfig())


def _make_step() -> LossTrainInput:
    train_td = TensorDict({"values": torch.zeros(1)}, batch_size=[1])
    minibatch_td = TensorDict({"returns": torch.zeros(1)}, batch_size=[1])
    shared_td = TensorDict({}, batch_size=[])
    scalars = LossScalars(epoch=0, agent_step=0, mb_idx=0)
    return LossTrainInput(train_td=train_td, minibatch_td=minibatch_td, shared_td=shared_td, scalars=scalars)


def test_loss_is_abstract():
    with pytest.raises(TypeError, match="abstract"):
        Loss(device=torch.device("cpu"), cfg=SimpleLossConfig())


def test_run_train_returns_structured_result():
    loss = _make_loss()
    result = loss.run_train(_make_step(), FakeContext())
    assert result.loss.item() == 0.0
    assert result.shared_td.batch_size == torch.Size([])
    assert result.metrics == {}
    assert result.stop_update_epoch is False


def test_state_dict_round_trip():
    loss = _make_loss(StatefulLoss)
    loss.running_mean.fill_(42.0)
    state = loss.state_dict()
    assert state["running_mean"].device == torch.device("cpu")

    loss2 = _make_loss(StatefulLoss)
    loss2.load_state_dict(state)
    assert torch.equal(loss2.running_mean, torch.tensor([42.0]))


def test_state_dict_strict_missing_key():
    loss = _make_loss(StatefulLoss)
    with pytest.raises(RuntimeError, match="Missing keys"):
        loss.load_state_dict({}, strict=True)


def test_loss_defaults_to_no_replay_buffer():
    assert _make_loss().replay is None


def test_loss_defaults_to_no_policy():
    assert _make_loss().policy is None


def test_attach_replay_buffer_stores_explicit_buffer_interface():
    replay = FakeReplayBuffer()
    loss = _make_loss()

    loss.attach_replay_buffer(replay)

    assert loss.replay is replay
    typed_replay: ReplayBuffer = loss.replay
    assert torch.equal(typed_replay.buffer["values"], torch.arange(3))


def test_loss_accepts_optional_policy():
    policy = torch.nn.Linear(1, 1)
    loss = ZeroLoss(device=torch.device("cpu"), cfg=SimpleLossConfig(), policy=policy)
    assert loss.policy is policy


def test_loss_train_input_tracks_scalars_and_indices():
    indices = torch.tensor([1, 3])
    step = LossTrainInput(
        train_td=TensorDict({}, batch_size=[]),
        minibatch_td=TensorDict({}, batch_size=[]),
        shared_td=TensorDict({}, batch_size=[]),
        scalars=LossScalars(epoch=7, agent_step=11, mb_idx=2),
        indices=indices,
    )
    assert step.scalars.epoch == 7
    assert step.scalars.agent_step == 11
    assert step.scalars.mb_idx == 2
    assert step.indices is indices


def test_on_epoch_start_defaults_to_noop():
    loss = _make_loss()
    assert loss.on_epoch_start(FakeContext()) is None


def test_on_train_phase_end_defaults_to_noop():
    loss = _make_loss()
    assert loss.on_train_phase_end(FakeContext()) is None


def test_loss_defaults_to_no_declared_dependencies():
    loss = _make_loss()
    assert loss.replay_field_specs() == ()
    assert loss.required_policy_output_keys() == set()
