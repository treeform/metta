from __future__ import annotations

import torch
from tensordict import TensorDict

from metta.rl.loss.cognitive_substrate.successor_features import (
    _prepare_successor_prediction_tensors,
    _unused_successor_prediction_anchor,
)


def test_prepare_successor_prediction_tensors_accepts_rank3_sequences_without_batch_metadata() -> None:
    policy_td = TensorDict(
        {
            "cognitive_substrate_pred_next_psi": torch.randn(2, 3, 4, dtype=torch.float32),
            "cognitive_substrate_psi": torch.randn(2, 3, 4, dtype=torch.float32),
        },
        batch_size=[2, 3],
    )
    sampled_mb = TensorDict(
        {
            "dones": torch.zeros((2, 3), dtype=torch.float32),
            "truncateds": torch.zeros((2, 3), dtype=torch.float32),
        },
        batch_size=[2, 3],
    )

    pred_next_psi_btF, psi_btF, resets_bt = _prepare_successor_prediction_tensors(policy_td, sampled_mb)

    assert pred_next_psi_btF.shape == (2, 3, 4)
    assert psi_btF.shape == (2, 3, 4)
    assert resets_bt.shape == (2, 3)
    assert not bool(resets_bt.any())


def test_unused_successor_prediction_anchor_keeps_predictor_in_graph_without_changing_loss() -> None:
    pred_next_psi = torch.randn(2, 3, 4, dtype=torch.float32, requires_grad=True)
    policy_td = TensorDict({"cognitive_substrate_pred_next_psi": pred_next_psi}, batch_size=[2, 3])

    anchor = _unused_successor_prediction_anchor(policy_td)

    assert anchor.shape == ()
    assert anchor.requires_grad
    torch.testing.assert_close(anchor, torch.zeros((), dtype=torch.float32), atol=0, rtol=0)
    anchor.backward()
    assert pred_next_psi.grad is not None
