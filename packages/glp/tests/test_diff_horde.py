from __future__ import annotations

import glp.ppo.diff_horde as diff_horde_module
import pytest
import torch


def _reverse_discounted_sum_reference(x: torch.Tensor, discounts: torch.Tensor) -> torch.Tensor:
    running = torch.zeros_like(x[:, -1, ...])
    expected = torch.zeros_like(x)
    for t in range(x.shape[1] - 1, -1, -1):
        running = x[:, t, ...] + discounts[:, t, ...] * running
        expected[:, t, ...] = running
    return expected


def test_gather_action_values_matches_manual_gather() -> None:
    torch.manual_seed(0)
    values = torch.randn((3, 5, 7, 4), dtype=torch.float32)
    actions = torch.randint(0, values.shape[2], (3, 5))

    gathered = diff_horde_module.gather_action_values(values, actions)
    manual = torch.stack(
        [values[batch_idx, time_idx, actions[batch_idx, time_idx]] for batch_idx in range(3) for time_idx in range(5)],
        dim=0,
    ).view(3, 5, 4)

    torch.testing.assert_close(gathered, manual)


def test_reverse_discounted_sum_matches_reference_loop() -> None:
    torch.manual_seed(0)
    x = torch.randn((4, 7, 3), dtype=torch.float32)
    discounts = torch.sigmoid(torch.randn_like(x))

    out = diff_horde_module.reverse_discounted_sum(x, discounts)

    torch.testing.assert_close(out, _reverse_discounted_sum_reference(x, discounts), rtol=1e-6, atol=1e-6)


def test_reverse_discounted_sum_matches_reference_loop_on_cuda() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    torch.manual_seed(1)
    device = torch.device("cuda")
    x = torch.randn((3, 8, 2), device=device, dtype=torch.float32)
    discounts = torch.sigmoid(torch.randn_like(x))

    out = diff_horde_module.reverse_discounted_sum(x, discounts)

    torch.testing.assert_close(out, _reverse_discounted_sum_reference(x, discounts), rtol=1e-4, atol=1e-4)


def test_diff_horde_delta_lambda_lambda0_matches_clipped_rho_delta() -> None:
    psi = torch.tensor([[[0.0], [1.0], [2.0], [3.0]]], dtype=torch.float32)
    phi = torch.tensor([[[0.0], [4.0], [5.0], [6.0]]], dtype=torch.float32)
    baseline = torch.tensor([[[0.0], [1.0], [1.5], [2.0]]], dtype=torch.float32)
    resets = torch.zeros((1, 4), dtype=torch.float32)
    rho = torch.tensor([[2.0, 0.5, 3.0, 1.0]], dtype=torch.float32)
    gamma = 0.9
    rho_clip = 1.0

    delta_lambda, metrics = diff_horde_module.diff_horde_delta_lambda(
        psi_btF=psi,
        phi_btF=phi,
        phi_bar_btF=baseline,
        resets_bt=resets,
        gamma=gamma,
        lambda_=0.0,
        rho_bt=rho,
        rho_clip=rho_clip,
    )

    delta = (phi[:, 1:, :] - baseline[:, 1:, :]) + gamma * psi[:, 1:, :] - psi[:, :-1, :]
    expected = rho[:, :-1].clamp(max=rho_clip).unsqueeze(-1) * delta
    expected_clipfrac = torch.tensor(2.0 / 3.0, dtype=torch.float32)

    torch.testing.assert_close(delta_lambda, expected, rtol=1e-6, atol=1e-6)
    torch.testing.assert_close(metrics["rho_clipfrac"], expected_clipfrac)


def test_diff_horde_delta_lambda_resets_block_bootstrap() -> None:
    psi = torch.zeros((1, 4, 1), dtype=torch.float32)
    phi = torch.ones((1, 4, 1), dtype=torch.float32)
    baseline = torch.zeros((1, 4, 1), dtype=torch.float32)
    resets = torch.tensor([[0.0, 0.0, 1.0, 0.0]], dtype=torch.float32)

    delta_lambda, _metrics = diff_horde_module.diff_horde_delta_lambda(
        psi_btF=psi,
        phi_btF=phi,
        phi_bar_btF=baseline,
        resets_bt=resets,
        gamma=1.0,
        lambda_=1.0,
    )

    expected = torch.tensor([[[2.0], [1.0], [1.0]]], dtype=torch.float32)
    torch.testing.assert_close(delta_lambda, expected, rtol=0.0, atol=0.0)


def test_diff_horde_update_phi_bar_agents_inplace_mutates() -> None:
    phi_bar = torch.zeros((3, 2), dtype=torch.float32)
    agent_ids = torch.tensor([0, 2], dtype=torch.long)
    phi = torch.tensor([[1.0, -1.0], [3.0, 5.0]], dtype=torch.float32)

    out = diff_horde_module.diff_horde_update_phi_bar_agents_(
        phi_bar_agentF=phi_bar,
        agent_ids_b=agent_ids,
        phi_bF=phi,
        eta=0.1,
    )

    expected = torch.zeros_like(phi_bar)
    expected[0] = torch.tensor([0.1, -0.1], dtype=torch.float32)
    expected[2] = torch.tensor([0.3, 0.5], dtype=torch.float32)

    assert out is phi_bar
    torch.testing.assert_close(phi_bar, expected, rtol=0.0, atol=0.0)
