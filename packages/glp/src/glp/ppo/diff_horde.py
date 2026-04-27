from __future__ import annotations

import torch
from torch import Tensor

from .discounted_sum_cuda import discounted_sum_cuda


def _as_vector_param(param: float | Tensor, *, size: int, device: torch.device, dtype: torch.dtype) -> Tensor:
    if isinstance(param, Tensor):
        param_tensor = param
    else:
        param_tensor = torch.tensor(param, device=device, dtype=dtype)

    param_tensor = param_tensor.to(device=device, dtype=dtype)
    if param_tensor.dim() == 0:
        return param_tensor.expand(size)
    if param_tensor.dim() == 1 and param_tensor.shape[0] == size:
        return param_tensor
    raise ValueError(f"Expected scalar or shape [{size}], got {tuple(param_tensor.shape)}")


def gather_action_values(values_btAF: Tensor, actions_bt: Tensor) -> Tensor:
    if values_btAF.dim() != 4:
        raise ValueError(f"Expected values with shape [B,T,A,F], got {tuple(values_btAF.shape)}")
    if actions_bt.dim() != 2:
        raise ValueError(f"Expected actions with shape [B,T], got {tuple(actions_bt.shape)}")

    actions_long = actions_bt.to(dtype=torch.int64)
    index = actions_long.unsqueeze(-1).unsqueeze(-1).expand(*actions_long.shape, 1, values_btAF.shape[-1])
    return values_btAF.gather(dim=2, index=index).squeeze(2)


def _discounted_sum_pytorch(start_state: Tensor, x: Tensor, discounts: Tensor) -> Tensor:
    if x.shape[0] == 0:
        return x

    if start_state.dim() < x.dim() - 1:
        for _ in range(x.dim() - 1 - start_state.dim()):
            start_state = start_state.unsqueeze(-1)

    acc_dtype = torch.float32 if x.dtype in (torch.float16, torch.bfloat16) else x.dtype
    x_acc = x.to(acc_dtype)
    discounts_acc = discounts.to(acc_dtype)
    current = discounts_acc[0] * start_state.to(acc_dtype) + x_acc[0]
    outputs = [current]
    for t in range(1, x.shape[0]):
        current = discounts_acc[t] * current + x_acc[t]
        outputs.append(current)
    return torch.stack(outputs, dim=0).to(x.dtype)


def _discounted_sum(start_state: Tensor, x: Tensor, discounts: Tensor) -> Tensor:
    if x.device.type == "cuda" and torch.version.hip is None:
        return discounted_sum_cuda(start_state, x, discounts)
    return _discounted_sum_pytorch(start_state, x, discounts)


def reverse_discounted_sum(x_btD: Tensor, discounts_btD: Tensor) -> Tensor:
    """
    Compute `y_t = x_t + discounts_t * y_{t+1}` over time dimension `T`, with `y_{T-1}=x_{T-1}`.

    This is equivalent to a forward discounted sum on the reversed sequence with `start_state=0`.
    """
    if x_btD.shape != discounts_btD.shape:
        raise ValueError(
            f"x and discounts must have the same shape, got {tuple(x_btD.shape)} vs {tuple(discounts_btD.shape)}"
        )
    if x_btD.dim() < 2:
        raise ValueError(f"Expected x with shape [B,T,...], got {tuple(x_btD.shape)}")
    if x_btD.shape[1] == 0:
        return x_btD

    x_rev_tbd = x_btD.flip(1).transpose(0, 1)
    discounts_rev_tbd = discounts_btD.flip(1).transpose(0, 1)
    start_state = torch.zeros_like(x_rev_tbd[0])
    out_rev_tbd = _discounted_sum(start_state, x_rev_tbd, discounts_rev_tbd)
    return out_rev_tbd.transpose(0, 1).flip(1)


def diff_horde_delta(
    *,
    psi_btF: Tensor,
    phi_btF: Tensor,
    phi_bar_btF: Tensor,
    resets_bt: Tensor,
    gamma: float | Tensor,
) -> Tensor:
    if psi_btF.shape != phi_btF.shape or psi_btF.shape != phi_bar_btF.shape:
        raise ValueError("psi_btF, phi_btF, and phi_bar_btF must have the same shape [B,T,F]")
    if psi_btF.dim() != 3:
        raise ValueError(f"Expected [B,T,F] tensors, got {tuple(psi_btF.shape)}")
    if resets_bt.shape != psi_btF.shape[:2]:
        raise ValueError(f"Expected resets_bt shape {tuple(psi_btF.shape[:2])}, got {tuple(resets_bt.shape)}")

    _, time_steps, features = psi_btF.shape
    if time_steps <= 1:
        return psi_btF[:, :0, :]

    gamma_f = _as_vector_param(gamma, size=features, device=psi_btF.device, dtype=psi_btF.dtype).view(1, 1, features)

    psi_t = psi_btF[:, :-1, :]
    psi_tp1 = psi_btF[:, 1:, :]
    phi_tp1 = phi_btF[:, 1:, :]
    phi_bar_tp1 = phi_bar_btF[:, 1:, :]
    mask_tp1 = (1.0 - resets_bt[:, 1:]).unsqueeze(-1)

    return (phi_tp1 - phi_bar_tp1) + mask_tp1 * gamma_f * psi_tp1 - psi_t


def diff_horde_forward_view_residual(
    *,
    delta_bt1F: Tensor,
    resets_bt: Tensor,
    gamma: float | Tensor,
    lambda_: float | Tensor,
    rho_bt: Tensor | None = None,
    rho_clip: float | None = None,
) -> tuple[Tensor, dict[str, Tensor]]:
    if delta_bt1F.dim() != 3:
        raise ValueError(f"Expected delta_bt1F with shape [B,T-1,F], got {tuple(delta_bt1F.shape)}")
    batch_size, time_steps_minus_one, features = delta_bt1F.shape
    if resets_bt.shape[0] != batch_size or resets_bt.shape[1] != time_steps_minus_one + 1:
        raise ValueError("Expected resets_bt with shape [B,T] matching delta_bt1F's [B,T-1]")

    gamma_f = _as_vector_param(gamma, size=features, device=delta_bt1F.device, dtype=delta_bt1F.dtype).view(
        1, 1, features
    )
    lambda_f = _as_vector_param(lambda_, size=features, device=delta_bt1F.device, dtype=delta_bt1F.dtype).view(
        1, 1, features
    )
    gamma_lambda_f = gamma_f * lambda_f
    mask_tp1 = (1.0 - resets_bt[:, 1:]).unsqueeze(-1)

    rho_t = None
    if rho_bt is not None:
        if rho_bt.shape != resets_bt.shape:
            raise ValueError(f"Expected rho_bt shape {tuple(resets_bt.shape)}, got {tuple(rho_bt.shape)}")
        rho_t = rho_bt[:, :-1].to(device=delta_bt1F.device, dtype=delta_bt1F.dtype).unsqueeze(-1)
        if rho_clip is not None:
            rho_t = rho_t.clamp(max=float(rho_clip))

    if rho_t is None:
        rho_t = torch.ones((batch_size, time_steps_minus_one, 1), device=delta_bt1F.device, dtype=delta_bt1F.dtype)

    delta_lambda = reverse_discounted_sum(rho_t * delta_bt1F, rho_t * mask_tp1 * gamma_lambda_f)
    metrics: dict[str, Tensor] = {
        "delta_lambda_abs_mean": delta_lambda.detach().abs().mean(),
    }
    if rho_bt is not None and rho_clip is not None:
        with torch.no_grad():
            rho_trim = rho_bt[:, :-1]
            metrics["rho_clipfrac"] = (rho_trim > float(rho_clip)).to(dtype=delta_bt1F.dtype).mean()
    return delta_lambda, metrics


def diff_horde_delta_lambda(
    *,
    psi_btF: Tensor,
    phi_btF: Tensor,
    phi_bar_btF: Tensor,
    resets_bt: Tensor,
    gamma: float | Tensor,
    lambda_: float | Tensor,
    rho_bt: Tensor | None = None,
    rho_clip: float | None = None,
) -> tuple[Tensor, dict[str, Tensor]]:
    delta = diff_horde_delta(
        psi_btF=psi_btF,
        phi_btF=phi_btF,
        phi_bar_btF=phi_bar_btF,
        resets_bt=resets_bt,
        gamma=gamma,
    )
    return diff_horde_forward_view_residual(
        delta_bt1F=delta,
        resets_bt=resets_bt,
        gamma=gamma,
        lambda_=lambda_,
        rho_bt=rho_bt,
        rho_clip=rho_clip,
    )


def diff_horde_update_phi_bar_agents_(
    *,
    phi_bar_agentF: Tensor,
    agent_ids_b: Tensor,
    phi_bF: Tensor,
    eta: float,
) -> Tensor:
    if phi_bar_agentF.dim() != 2:
        raise ValueError(f"Expected phi_bar_agentF with shape [N_agents,F], got {tuple(phi_bar_agentF.shape)}")
    if agent_ids_b.dim() != 1:
        raise ValueError(f"Expected agent_ids_b with shape [B], got {tuple(agent_ids_b.shape)}")
    if phi_bF.dim() != 2:
        raise ValueError(f"Expected phi_bF with shape [B,F], got {tuple(phi_bF.shape)}")
    if phi_bF.shape[1] != phi_bar_agentF.shape[1]:
        raise ValueError("phi_bF must have the same F as phi_bar_agentF")

    agent_ids_long = agent_ids_b.to(dtype=torch.int64)
    current = phi_bar_agentF[agent_ids_long]
    phi_bar_agentF[agent_ids_long] = current + float(eta) * (phi_bF - current)
    return phi_bar_agentF


__all__ = [
    "diff_horde_delta",
    "diff_horde_delta_lambda",
    "diff_horde_forward_view_residual",
    "diff_horde_update_phi_bar_agents_",
    "gather_action_values",
    "reverse_discounted_sum",
]
