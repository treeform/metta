from types import SimpleNamespace

import pytest
import torch
from tensordict import TensorDict

import metta.rl.loss.rnd as rnd_module
from metta.rl.loss.rnd import RNDLossConfig
from metta.rl.training.trajectory_isolation import TrajectoryIsolationSliceConfig


class _PolicyRegistry:
    def get(self, name: str) -> object:
        _ = name
        return SimpleNamespace()


class _StaticAllReduce:
    def __init__(self, reductions: list[float]) -> None:
        self.is_distributed = True
        self._reductions = reductions
        self._idx = 0

    def all_reduce(self, tensor: torch.Tensor, op: object = None) -> torch.Tensor:
        _ = op
        tensor.copy_(torch.as_tensor(self._reductions[self._idx], device=tensor.device, dtype=tensor.dtype))
        self._idx += 1
        return tensor


class _RejectAllReduce:
    is_distributed = True

    def all_reduce(self, tensor: torch.Tensor, op: object = None) -> torch.Tensor:
        _ = tensor, op
        raise AssertionError("run_rollout_postprocess should not synchronize across ranks")


class _FakeDDP(torch.nn.Module):
    def __init__(self, module: torch.nn.Module) -> None:
        super().__init__()
        self.module = module
        self.forward_calls = 0

    def forward(self, embeddings: torch.Tensor) -> torch.Tensor:
        self.forward_calls += 1
        return self.module(embeddings)


def _make_context(distributed: object | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        current_slice_cfg=TrajectoryIsolationSliceConfig(
            name="default",
            env_ratio=1.0,
            policies=["learner0"],
            primary_policy="learner0",
        ),
        distributed=distributed,
    )


def test_rnd_loss_rollout_adds_intrinsic_bonus() -> None:
    torch.manual_seed(0)
    cfg = RNDLossConfig(
        embedding_key="core",
        reward_scale=1.0,
        normalize_rewards=False,
        hidden_features=[8],
        target_dim=6,
    )
    loss = cfg.create(_PolicyRegistry(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "rlexplore_rnd")

    rollout_td = TensorDict(
        {
            "learner0": TensorDict(
                {
                    "rewards": torch.zeros(2, dtype=torch.float32),
                    "core": torch.tensor([[0.5, -0.25, 1.0, 0.75], [-1.0, 0.1, 0.2, 0.3]], dtype=torch.float32),
                },
                batch_size=[2],
            )
        },
        batch_size=[2],
    )

    loss.rollout_postprocess(rollout_td, _make_context())

    learner_td = rollout_td["learner0"]
    assert loss.predictor is not None
    assert loss.target is not None
    with torch.no_grad():
        expected_bonus = torch.nn.functional.mse_loss(
            loss.predictor(learner_td["core"]),
            loss.target(learner_td["core"]),
            reduction="none",
        ).mean(dim=-1)
    torch.testing.assert_close(learner_td["rewards"], expected_bonus)
    assert loss.loss_tracker["rnd_bonus_raw"][-1] > 0.0


def test_rnd_loss_train_updates_predictor_without_policy_loss() -> None:
    torch.manual_seed(0)
    cfg = RNDLossConfig(
        embedding_key="core",
        reward_scale=0.0,
        normalize_rewards=False,
        hidden_features=[8],
        target_dim=6,
        predictor_lr=1e-2,
    )
    loss = cfg.create(_PolicyRegistry(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "rlexplore_rnd")
    context = _make_context()

    rollout_td = TensorDict(
        {
            "learner0": TensorDict(
                {
                    "rewards": torch.zeros(2, dtype=torch.float32),
                    "core": torch.tensor([[0.5, -0.25, 1.0, 0.75], [-1.0, 0.1, 0.2, 0.3]], dtype=torch.float32),
                },
                batch_size=[2],
            )
        },
        batch_size=[2],
    )
    loss.rollout_postprocess(rollout_td, context)

    assert loss.predictor is not None
    before = [param.detach().clone() for param in loss.predictor.parameters()]

    policy_td = TensorDict(
        {
            "core": torch.tensor(
                [
                    [[0.5, -0.25, 1.0, 0.75], [-1.0, 0.1, 0.2, 0.3]],
                    [[0.4, 0.2, -0.3, 0.9], [1.0, -0.5, 0.25, 0.0]],
                ],
                dtype=torch.float32,
            )
        },
        batch_size=[2, 2],
    )
    shared = TensorDict({"policy_td": policy_td, "sampled_mb": TensorDict({}, batch_size=[2, 2])}, batch_size=[])

    returned_loss, _, _ = loss.train(shared, context, mb_idx=0)

    assert returned_loss.item() == 0.0
    assert any(not torch.equal(prev, curr) for prev, curr in zip(before, loss.predictor.parameters(), strict=True))
    assert loss.loss_tracker["rnd_predictor_loss"][-1] > 0.0


def test_rnd_loss_rollout_normalization_uses_local_batch_stats() -> None:
    cfg = RNDLossConfig(
        embedding_key="core",
        reward_scale=1.0,
        normalize_rewards=True,
        hidden_features=[8],
        target_dim=6,
        reward_clip=None,
    )
    batch = torch.tensor([[0.5, -0.25, 1.0, 0.75], [-1.0, 0.1, 0.2, 0.3]], dtype=torch.float32)

    loss = cfg.create(_PolicyRegistry(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "rlexplore_rnd")
    torch.manual_seed(0)
    raw_bonus = loss._prediction_error(batch)
    local_batch_sq_mean = raw_bonus.pow(2).mean()
    expected_scale = torch.sqrt(local_batch_sq_mean + float(cfg.reward_rms_epsilon))

    rollout_td = TensorDict(
        {"learner0": TensorDict({"rewards": torch.zeros(2, dtype=torch.float32), "core": batch}, batch_size=[2])},
        batch_size=[2],
    )

    loss.rollout_postprocess(rollout_td, _make_context(distributed=_RejectAllReduce()))

    torch.testing.assert_close(loss.reward_rms_sq, local_batch_sq_mean)
    torch.testing.assert_close(rollout_td["learner0"]["rewards"], raw_bonus / expected_scale)


def test_rnd_loss_train_uses_ddp_wrapper_forward(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rnd_module, "DDP", _FakeDDP)

    cfg = RNDLossConfig(
        embedding_key="core",
        reward_scale=0.0,
        normalize_rewards=False,
        hidden_features=[8],
        target_dim=3,
        predictor_lr=1e-2,
    )
    loss = cfg.create(_PolicyRegistry(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "rlexplore_rnd")
    loss.predictor = _FakeDDP(torch.nn.Linear(4, 3))
    loss.target = torch.nn.Linear(4, 3)
    for param in loss.target.parameters():
        param.requires_grad = False
    loss.predictor_opt = torch.optim.SGD(loss.predictor.parameters(), lr=1e-2)
    loss.input_dim = 4

    predictor_loss = loss._update_predictor(torch.randn(5, 4))

    assert predictor_loss is not None
    assert loss.predictor.forward_calls == 1


def test_rnd_loss_train_backprops_when_other_ranks_have_updates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rnd_module, "DDP", _FakeDDP)
    monkeypatch.setattr(torch, "rand", lambda shape, device=None: torch.ones(shape, device=device))

    cfg = RNDLossConfig(
        embedding_key="core",
        reward_scale=0.0,
        normalize_rewards=False,
        hidden_features=[8],
        target_dim=3,
        predictor_lr=1e-2,
        update_proportion=0.5,
    )
    loss = cfg.create(_PolicyRegistry(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "rlexplore_rnd")
    loss.predictor = _FakeDDP(torch.nn.Linear(4, 3))
    loss.target = torch.nn.Linear(4, 3)
    for param in loss.target.parameters():
        param.requires_grad = False
    loss.predictor_opt = torch.optim.SGD(loss.predictor.parameters(), lr=1e-2)
    loss.input_dim = 4

    predictor_loss = loss._update_predictor(
        torch.randn(5, 4),
        _make_context(distributed=_StaticAllReduce([1.0])),
    )

    assert predictor_loss is not None
    assert predictor_loss.item() == 0.0
    assert loss.predictor.forward_calls == 1


def test_rnd_loss_uses_global_mask_sum_for_distributed_updates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        torch,
        "rand",
        lambda shape, device=None: torch.tensor([0.0, 0.9, 0.1, 0.8], device=device),
    )

    cfg = RNDLossConfig(
        embedding_key="core",
        reward_scale=0.0,
        normalize_rewards=False,
        hidden_features=[],
        target_dim=1,
        predictor_lr=1e-3,
        update_proportion=0.5,
    )
    loss = cfg.create(_PolicyRegistry(), SimpleNamespace(), SimpleNamespace(), torch.device("cpu"), "rlexplore_rnd")
    loss.predictor = torch.nn.Linear(2, 1, bias=False)
    loss.target = torch.nn.Linear(2, 1, bias=False)
    for param in loss.target.parameters():
        param.requires_grad = False
    with torch.no_grad():
        loss.predictor.weight.copy_(torch.tensor([[1.0, 0.0]], dtype=torch.float32))
        loss.target.weight.zero_()
    loss.predictor_opt = torch.optim.SGD(loss.predictor.parameters(), lr=0.0)
    loss.input_dim = 2

    predictor_loss = loss._update_predictor(
        torch.tensor(
            [
                [1.0, 0.0],
                [2.0, 0.0],
                [3.0, 0.0],
                [4.0, 0.0],
            ],
            dtype=torch.float32,
        ),
        _make_context(distributed=_StaticAllReduce([4.0])),
    )

    assert predictor_loss is not None
    assert predictor_loss.item() == pytest.approx(2.5)
