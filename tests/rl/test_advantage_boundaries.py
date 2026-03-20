from __future__ import annotations

import torch

from metta.rl.advantage import episode_boundary_mask, zero_advantages_on_episode_boundaries


def test_episode_boundary_mask_includes_truncateds() -> None:
    dones = torch.tensor([[0.0, 1.0, 0.0]])
    truncateds = torch.tensor([[1.0, 0.0, 0.0]])

    mask = episode_boundary_mask(dones, truncateds)

    assert torch.equal(mask, torch.tensor([[True, True, False]]))


def test_zero_advantages_on_episode_boundaries_masks_dummy_steps() -> None:
    advantages = torch.tensor([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    dones = torch.tensor([[0.0, 1.0, 0.0], [0.0, 0.0, 0.0]])
    truncateds = torch.tensor([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])

    masked = zero_advantages_on_episode_boundaries(
        advantages,
        dones=dones,
        truncateds=truncateds,
    )

    expected = torch.tensor([[1.0, 0.0, 3.0], [0.0, 5.0, 6.0]])
    assert torch.equal(masked, expected)
