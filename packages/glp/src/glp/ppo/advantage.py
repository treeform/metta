from __future__ import annotations

import importlib
from contextlib import nullcontext

import einops
import torch
from torch import Tensor

from . import mps

__all__ = [
    "compute_advantage",
    "compute_delta_lambda",
    "episode_boundary_mask",
    "normalize_advantage_distributed",
    "td_lambda_reverse_scan",
    "td_lambda_reverse_scan_cuda",
    "td_lambda_reverse_scan_pytorch",
    "zero_advantages_on_episode_boundaries",
]

_GLP_ADVANTAGE_OP = "glp::compute_puff_advantage"


def _has_glp_advantage_op() -> bool:
    namespace = getattr(torch.ops, "glp", None)
    return namespace is not None and hasattr(namespace, "compute_puff_advantage")


def _ensure_glp_advantage_op_registered() -> None:
    if _has_glp_advantage_op():
        return

    try:
        importlib.import_module("glp._C")
    except ImportError as err:
        raise RuntimeError(
            "Training requires the glp._C extension, which could not be loaded. "
            "Build glp with its C++ extension before using CPU/CUDA advantage kernels."
        ) from err

    if not _has_glp_advantage_op():
        raise RuntimeError(
            "glp Torch op registration missing: expected torch.ops.glp.compute_puff_advantage after importing glp._C"
        )


def _has_glp_advantage_kernel(dispatch_key: str) -> bool:
    if not _has_glp_advantage_op():
        return False

    return bool(torch._C._dispatch_has_kernel_for_dispatch_key(_GLP_ADVANTAGE_OP, dispatch_key))


def _has_glp_advantage_cpu_kernel() -> bool:
    return _has_glp_advantage_kernel("CPU")


def _has_glp_advantage_cuda_kernel() -> bool:
    return _has_glp_advantage_kernel("CUDA")


def _run_glp_advantage_op(
    values: Tensor,
    rewards: Tensor,
    dones: Tensor,
    importance_sampling_ratio: Tensor,
    advantages: Tensor,
    gamma: float,
    gae_lambda: float,
    vtrace_rho_clip: float,
    vtrace_c_clip: float,
) -> None:
    torch.ops.glp.compute_puff_advantage(
        values,
        rewards,
        dones,
        importance_sampling_ratio,
        advantages,
        gamma,
        gae_lambda,
        vtrace_rho_clip,
        vtrace_c_clip,
    )


def _validate_vtrace_inputs(
    values: Tensor,
    rewards: Tensor,
    dones: Tensor,
    importance_sampling_ratio: Tensor,
    advantages: Tensor,
) -> None:
    if values.dim() != 2:
        raise ValueError(f"values must be rank-2 [batch, time], got shape {tuple(values.shape)}")

    expected_shape = values.shape
    for name, tensor in (
        ("rewards", rewards),
        ("dones", dones),
        ("importance_sampling_ratio", importance_sampling_ratio),
        ("advantages", advantages),
    ):
        if tensor.shape != expected_shape:
            raise ValueError(f"{name} must match values shape {tuple(expected_shape)}, got {tuple(tensor.shape)}")


def _resolve_backend(device: torch.device) -> str:
    return "mps" if device.type == "mps" or torch.version.hip is not None else device.type


def td_lambda_reverse_scan_pytorch(delta: Tensor, mask_next: Tensor, gamma_lambda: float) -> Tensor:
    running = torch.zeros_like(delta[:, -1])
    out = torch.zeros_like(delta)
    for t in range(delta.shape[1] - 1, -1, -1):
        running = delta[:, t] + gamma_lambda * mask_next[:, t] * running
        out[:, t] = running
    return out


def td_lambda_reverse_scan_cuda(delta: Tensor, mask_next: Tensor, gamma_lambda: float) -> Tensor:
    from .discounted_sum_cuda import discounted_sum_cuda  # noqa: PLC0415

    discounts = gamma_lambda * mask_next
    batch_size = delta.shape[0]
    start_state = torch.zeros((batch_size,), device=delta.device, dtype=delta.dtype)
    x_rev = delta.flip(1).transpose(0, 1)
    discounts_rev = discounts.flip(1).transpose(0, 1)
    return discounted_sum_cuda(start_state, x_rev, discounts_rev).transpose(0, 1).flip(1)


def td_lambda_reverse_scan(delta: Tensor, mask_next: Tensor, gamma_lambda: float) -> Tensor:
    if delta.device.type == "cuda" and torch.version.hip is None:
        return td_lambda_reverse_scan_cuda(delta, mask_next, gamma_lambda)
    return td_lambda_reverse_scan_pytorch(delta, mask_next, gamma_lambda)


def compute_delta_lambda(
    *,
    values: Tensor,
    rewards: Tensor,
    dones: Tensor,
    gamma: float,
    gae_lambda: float,
) -> Tensor:
    _, tt = values.shape
    delta_lambda = torch.zeros_like(values)
    if tt <= 1:
        return delta_lambda

    terminal_next = dones[:, 1:]
    mask_next = 1.0 - terminal_next
    delta = rewards[:, 1:] + gamma * mask_next * values[:, 1:] - values[:, :-1]

    gamma_lambda = float(gamma * gae_lambda)
    delta_lambda[:, :-1] = td_lambda_reverse_scan(delta, mask_next, gamma_lambda)
    return delta_lambda


def episode_boundary_mask(
    dones: Tensor,
    truncateds: Tensor | None = None,
) -> Tensor:
    mask = dones.bool()
    if truncateds is not None:
        mask = torch.logical_or(mask, truncateds.bool())
    return mask


def zero_advantages_on_episode_boundaries(
    advantages: Tensor,
    *,
    dones: Tensor,
    truncateds: Tensor | None = None,
) -> Tensor:
    boundary_mask = episode_boundary_mask(dones, truncateds)
    if bool(boundary_mask.any()):
        advantages = advantages.masked_fill(boundary_mask, 0.0)
    return advantages


def normalize_advantage_distributed(adv: Tensor, norm_adv: bool = True) -> Tensor:
    """Normalize advantages with distributed training support while preserving shape."""
    if not norm_adv:
        return adv

    if torch.distributed.is_initialized():
        adv_flat = adv.view(-1)
        local_sum = einops.rearrange(adv_flat.sum(), "-> 1")
        local_sq_sum = einops.rearrange((adv_flat * adv_flat).sum(), "-> 1")
        local_count = torch.tensor([adv_flat.numel()], dtype=adv.dtype, device=adv.device)
        stats = einops.rearrange(torch.stack((local_sum, local_sq_sum, local_count)), "stat one -> (stat one)")
        torch.distributed.all_reduce(stats, op=torch.distributed.ReduceOp.SUM)

        global_sum, global_sq_sum, global_count = stats[0], stats[1], stats[2]
        global_mean = global_sum / global_count
        global_var = (global_sq_sum / global_count) - (global_mean * global_mean)
        global_std = torch.sqrt(global_var.clamp(min=1e-8))
        return (adv - global_mean) / (global_std + 1e-8)

    return (adv - adv.mean()) / (adv.std() + 1e-8)


def compute_advantage(
    values: Tensor,
    rewards: Tensor,
    dones: Tensor,
    importance_sampling_ratio: Tensor,
    advantages: Tensor,
    gamma: float,
    gae_lambda: float,
    device: torch.device,
    vtrace_rho_clip: float = 1.0,
    vtrace_c_clip: float = 1.0,
) -> Tensor:
    """Compute V-trace advantages with strict glp-owned backend dispatch."""

    _validate_vtrace_inputs(values, rewards, dones, importance_sampling_ratio, advantages)

    if values.shape[1] <= 1:
        advantages = advantages.to(device)
        advantages.zero_()
        return advantages

    backend = _resolve_backend(device)
    if backend == "mps":
        return mps.advantage(
            values,
            rewards,
            dones,
            importance_sampling_ratio,
            vtrace_rho_clip,
            vtrace_c_clip,
            gamma,
            gae_lambda,
            device,
        )

    if backend not in {"cpu", "cuda"}:
        raise RuntimeError(f"Unsupported advantage backend: {backend}")

    _ensure_glp_advantage_op_registered()
    if backend == "cuda" and not _has_glp_advantage_cuda_kernel():
        raise RuntimeError(
            "system.device resolved to CUDA, but glp was built without its CUDA advantage kernel. "
            "Reinstall glp with FORCE_CUDA=1 after setting CUDA_HOME/CUDA_PATH (or adding nvcc to PATH), "
            "or run with system.device=cpu."
        )
    if backend == "cpu" and not _has_glp_advantage_cpu_kernel():
        raise RuntimeError("system.device resolved to CPU, but glp was built without its CPU advantage kernel.")

    values, rewards, dones, importance_sampling_ratio, advantages = [
        tensor.to(device).contiguous() for tensor in (values, rewards, dones, importance_sampling_ratio, advantages)
    ]

    device_context = torch.cuda.device(device) if backend == "cuda" else nullcontext()
    with device_context:
        _run_glp_advantage_op(
            values,
            rewards,
            dones,
            importance_sampling_ratio,
            advantages,
            gamma,
            gae_lambda,
            vtrace_rho_clip,
            vtrace_c_clip,
        )

    return advantages
