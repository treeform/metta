from __future__ import annotations

import torch
from torch import Tensor


def advantage(
    values: Tensor,
    rewards: Tensor,
    dones: Tensor,
    importance_sampling_ratio: Tensor,
    vtrace_rho_clip: float,
    vtrace_c_clip: float,
    gamma: float,
    gae_lambda: float,
    device: torch.device,
) -> Tensor:
    """Pure PyTorch advantage implementation for MPS-compatible backends."""

    values = values.contiguous().to(device)
    rewards = rewards.contiguous().to(device)
    dones = dones.contiguous().to(device)
    importance_sampling_ratio = importance_sampling_ratio.contiguous().to(device)

    batch_size, horizon = rewards.shape
    advantages = torch.zeros_like(values, device=device)

    rho = torch.clamp(importance_sampling_ratio, max=vtrace_rho_clip)
    c = torch.clamp(importance_sampling_ratio, max=vtrace_c_clip)
    next_non_terminal = 1.0 - dones[:, 1:]
    delta = rho[:, :-1] * (rewards[:, 1:] + gamma * values[:, 1:] * next_non_terminal - values[:, :-1])
    gamma_lambda = gamma * gae_lambda

    last_puffer_lambda = torch.zeros(batch_size, device=device)
    for t in range(horizon - 2, -1, -1):
        last_puffer_lambda = delta[:, t] + gamma_lambda * c[:, t] * last_puffer_lambda * next_non_terminal[:, t]
        advantages[:, t] = last_puffer_lambda

    return advantages
