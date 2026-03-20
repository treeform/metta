from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn as nn
from cortex import AxonCellConfig
from cortex.stacks import build_cortex_auto_config
from tensordict import TensorDict

from metta.agent.components.cortex import CortexTD, CortexTDConfig


class _RecordingStack(nn.Module):
    def __init__(self, d_hidden: int) -> None:
        super().__init__()
        self.cfg = SimpleNamespace(d_hidden=d_hidden, routed_adapter=None)
        self.last_forward_resets: torch.Tensor | None = None
        self.last_step_resets: torch.Tensor | None = None

    def _state(self, *, batch: int, device: torch.device, dtype: torch.dtype) -> TensorDict:
        return TensorDict(
            {"h": torch.zeros(batch, 1, device=device, dtype=dtype)},
            batch_size=[batch],
            device=device,
        )

    def forward(
        self,
        x: torch.Tensor,
        state: TensorDict | None = None,
        *,
        resets: torch.Tensor | None = None,
        route_ids: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, TensorDict]:
        del state, route_ids
        self.last_forward_resets = None if resets is None else resets.detach().clone()
        return x, self._state(batch=x.shape[0], device=x.device, dtype=x.dtype)

    def step(
        self,
        x: torch.Tensor,
        state: TensorDict | None = None,
        *,
        resets: torch.Tensor | None = None,
        route_ids: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, TensorDict]:
        del state, route_ids
        self.last_step_resets = None if resets is None else resets.detach().clone()
        return x, self._state(batch=x.shape[0], device=x.device, dtype=x.dtype)

    def reset_state(self, state: TensorDict | None, mask: torch.Tensor) -> TensorDict | None:
        if state is None:
            return None
        next_state = state.clone()
        next_state["h"][mask] = 0
        return next_state


def _make_cortex_td(*, pass_state_during_training: bool) -> tuple[CortexTD, _RecordingStack]:
    config = CortexTDConfig(
        in_key="obs_features",
        out_key="core",
        d_hidden=4,
        out_features=4,
        pass_state_during_training=pass_state_during_training,
        stack_cfg=build_cortex_auto_config(d_hidden=4, num_layers=1, layers=[[AxonCellConfig()]]),
    )
    component = CortexTD(config)
    stack = _RecordingStack(d_hidden=4)
    component.stack = stack
    return component, stack


def test_cortex_td_rollout_step_resets_on_done_or_truncated() -> None:
    component, stack = _make_cortex_td(pass_state_during_training=False)
    batch = 2
    td = TensorDict(
        {
            "obs_features": torch.randn(batch, 4),
            "dones": torch.tensor([0.0, 1.0]),
            "truncateds": torch.tensor([1.0, 0.0]),
            "agent_slot_ids": torch.arange(batch, dtype=torch.long).view(batch, 1),
            "batch": torch.full((batch,), batch, dtype=torch.long),
            "bptt": torch.ones(batch, dtype=torch.long),
        },
        batch_size=[batch],
    )

    component(td)

    assert stack.last_step_resets is not None
    assert torch.equal(stack.last_step_resets, torch.tensor([True, True]))


def test_cortex_td_training_sequence_resets_on_done_or_truncated() -> None:
    component, stack = _make_cortex_td(pass_state_during_training=False)
    batch = 2
    bptt = 3
    total = batch * bptt
    td = TensorDict(
        {
            "obs_features": torch.randn(total, 4),
            "dones": torch.tensor([0.0, 1.0, 0.0, 0.0, 0.0, 0.0]),
            "truncateds": torch.tensor([0.0, 0.0, 1.0, 1.0, 0.0, 0.0]),
            "agent_slot_ids": torch.tensor([[0], [0], [0], [1], [1], [1]], dtype=torch.long),
            "batch": torch.full((total,), batch, dtype=torch.long),
            "bptt": torch.full((total,), bptt, dtype=torch.long),
        },
        batch_size=[total],
    )

    component(td)

    assert stack.last_forward_resets is not None
    expected = torch.tensor([[False, True, True], [True, True, False]])
    assert torch.equal(stack.last_forward_resets, expected)


def test_cortex_td_rollout_done_step_does_not_carry_state_forward() -> None:
    component, _stack = _make_cortex_td(pass_state_during_training=False)

    td_done = TensorDict(
        {
            "obs_features": torch.randn(1, 4),
            "dones": torch.tensor([1.0]),
            "truncateds": torch.tensor([0.0]),
            "agent_slot_ids": torch.tensor([[0]], dtype=torch.long),
            "batch": torch.ones(1, dtype=torch.long),
            "bptt": torch.ones(1, dtype=torch.long),
        },
        batch_size=[1],
    )
    component(td_done)

    assert component._rollout_current_state is not None
    assert torch.equal(component._rollout_current_state["h"], torch.zeros(1, 1))
