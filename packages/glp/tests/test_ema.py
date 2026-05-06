from types import SimpleNamespace

import pytest
import torch
from glp.core.loss import LossScalars, LossTrainInput
from glp.ema import EMALoss, EMALossConfig
from tensordict import TensorDict


class _Spec:
    def keys(self, include_nested: bool = False) -> list[str]:
        return ["obs"]


class DummyEMAPolicy(torch.nn.Module):
    def __init__(
        self,
        *,
        weight: float,
        prediction_key: str = "EMA_pred_output_2",
        batch_key: str = "batch",
        bptt_key: str = "bptt",
    ) -> None:
        super().__init__()
        self.linear = torch.nn.Linear(1, 1, bias=False)
        self.prediction_key = prediction_key
        self.batch_key = batch_key
        self.bptt_key = bptt_key
        self.forward_metadata: list[tuple[int, int]] = []
        with torch.no_grad():
            self.linear.weight.fill_(weight)

    def forward(self, td: TensorDict) -> TensorDict:
        if self.batch_key in td and self.bptt_key in td:
            self.forward_metadata.append((int(td[self.batch_key][0].item()), int(td[self.bptt_key][0].item())))
        td[self.prediction_key] = self.linear(td["obs"].to(dtype=torch.float32))
        return td

    def get_agent_experience_spec(self) -> _Spec:
        return _Spec()


def _make_step(policy: DummyEMAPolicy) -> LossTrainInput:
    obs = torch.tensor([[[1.0], [3.0]]], dtype=torch.float32)
    flat_train_td = TensorDict({"obs": obs.reshape(2, 1)}, batch_size=[2])
    flat_train_td = policy(flat_train_td)
    return LossTrainInput(
        train_td=flat_train_td.reshape(1, 2),
        minibatch_td=TensorDict({}, batch_size=[1, 2]),
        shared_td=TensorDict({"token": torch.tensor(1.0)}, batch_size=[]),
        scalars=LossScalars(epoch=0, agent_step=0, mb_idx=0),
    )


def _make_context() -> SimpleNamespace:
    return SimpleNamespace(epoch=0, agent_step=0, policy_assets=None)


def test_ema_loss_updates_target_model_and_reports_metrics() -> None:
    policy = DummyEMAPolicy(weight=2.0)
    loss = EMALoss(device=torch.device("cpu"), cfg=EMALossConfig(decay=0.5, loss_coef=1.0), policy=policy)
    loss._ensure_target_model()

    with torch.no_grad():
        policy.linear.weight.fill_(4.0)

    step = _make_step(policy)
    result = loss.run_train(step, _make_context())

    assert result.shared_td is step.shared_td
    assert result.loss.item() == pytest.approx(5.0)
    assert result.metrics["EMA_mse_loss"] == pytest.approx(5.0)
    assert loss.target_model is not None
    assert loss.target_model.linear.weight.item() == pytest.approx(3.0)


def test_ema_loss_state_dict_restores_target_model() -> None:
    policy = DummyEMAPolicy(weight=2.0)
    loss = EMALoss(device=torch.device("cpu"), cfg=EMALossConfig(decay=0.5, loss_coef=1.0), policy=policy)
    loss._ensure_target_model()

    with torch.no_grad():
        policy.linear.weight.fill_(6.0)

    loss.run_train(_make_step(policy), _make_context())
    state = loss.state_dict()

    restored = EMALoss(
        device=torch.device("cpu"),
        cfg=EMALossConfig(decay=0.9, loss_coef=1.0),
        policy=DummyEMAPolicy(weight=10.0),
    )
    missing, unexpected = restored.load_state_dict(state, strict=False)

    assert missing == []
    assert unexpected == []
    assert state["target_model"]["linear.weight"].device == torch.device("cpu")
    assert restored.target_model is not None
    assert restored.target_model.linear.weight.item() == pytest.approx(4.0)


def test_ema_declares_policy_dependencies() -> None:
    loss = EMALoss(device=torch.device("cpu"), cfg=EMALossConfig(decay=0.5, loss_coef=1.0))
    assert loss.replay_field_specs() == ()
    assert loss.required_policy_output_keys() == {"EMA_pred_output_2"}


def test_ema_uses_configurable_prediction_and_metadata_keys() -> None:
    prediction_key = "ema_pred"
    metric_key = "ema_loss"
    cfg = EMALossConfig(
        decay=0.5,
        loss_coef=1.0,
        prediction_key=prediction_key,
        batch_key="seq_batch",
        bptt_key="seq_bptt",
        mse_metric_key=metric_key,
    )
    policy = DummyEMAPolicy(
        weight=2.0,
        prediction_key=prediction_key,
        batch_key=cfg.batch_key,
        bptt_key=cfg.bptt_key,
    )
    loss = EMALoss(device=torch.device("cpu"), cfg=cfg, policy=policy)
    step = _make_step(policy)

    result = loss.run_train(step, _make_context())

    assert metric_key in result.metrics
    assert isinstance(loss.target_model, DummyEMAPolicy)
    assert loss.target_model.forward_metadata == [(1, 2)]
