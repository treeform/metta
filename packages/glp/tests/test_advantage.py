from __future__ import annotations

import glp.ppo.advantage as advantage_module
import glp.ppo.discounted_sum_cuda as discounted_sum_module
import pytest
import torch


def _sample_inputs() -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    values = torch.tensor(
        [[1.0, 0.5, -0.5, 0.0], [0.2, 0.3, 0.4, 0.1]],
        dtype=torch.float32,
    )
    rewards = torch.tensor(
        [[0.0, 1.0, -0.5, 0.25], [0.0, 0.2, 0.1, -0.2]],
        dtype=torch.float32,
    )
    dones = torch.tensor(
        [[0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 1.0, 0.0]],
        dtype=torch.float32,
    )
    importance = torch.tensor(
        [[1.2, 0.6, 2.5, 1.0], [0.7, 1.4, 0.8, 1.0]],
        dtype=torch.float32,
    )
    return values, rewards, dones, importance


def _reference_vtrace(
    values: torch.Tensor,
    rewards: torch.Tensor,
    dones: torch.Tensor,
    importance: torch.Tensor,
    gamma: float,
    gae_lambda: float,
    rho_clip: float,
    c_clip: float,
) -> torch.Tensor:
    out = torch.zeros_like(values)
    if values.shape[1] <= 1:
        return out

    running = torch.zeros_like(values[:, 0])
    for t in range(values.shape[1] - 2, -1, -1):
        t_next = t + 1
        next_non_terminal = 1.0 - dones[:, t_next]
        rho_t = torch.clamp(importance[:, t], max=rho_clip)
        c_t = torch.clamp(importance[:, t], max=c_clip)
        delta = rho_t * (rewards[:, t_next] + gamma * values[:, t_next] * next_non_terminal - values[:, t])
        running = delta + gamma * gae_lambda * c_t * next_non_terminal * running
        out[:, t] = running
    return out


def _discounted_sum_reference(
    start_state: torch.Tensor,
    x: torch.Tensor,
    discounts: torch.Tensor,
) -> torch.Tensor:
    aligned = start_state
    for _ in range(x.dim() - 1 - start_state.dim()):
        aligned = aligned.unsqueeze(-1)
    if tuple(aligned.shape) != tuple(x.shape[1:]):
        aligned = aligned.expand(x.shape[1:])

    outputs = []
    current = discounts[0] * aligned + x[0]
    outputs.append(current)
    for t in range(1, x.shape[0]):
        current = discounts[t] * current + x[t]
        outputs.append(current)
    return torch.stack(outputs, dim=0)


def test_compute_advantage_matches_reference_vtrace_on_mps_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(advantage_module, "_resolve_backend", lambda _device: "mps")

    values, rewards, dones, importance = _sample_inputs()
    advantages = torch.zeros_like(values)

    out = advantage_module.compute_advantage(
        values=values,
        rewards=rewards,
        dones=dones,
        importance_sampling_ratio=importance,
        advantages=advantages,
        gamma=0.99,
        gae_lambda=0.95,
        device=torch.device("cpu"),
        vtrace_rho_clip=1.0,
        vtrace_c_clip=1.0,
    )

    expected = _reference_vtrace(values, rewards, dones, importance, 0.99, 0.95, 1.0, 1.0)
    torch.testing.assert_close(out, expected)


def test_compute_advantage_zeros_single_step_sequences() -> None:
    values = torch.tensor([[1.0], [2.0]], dtype=torch.float32)
    rewards = torch.tensor([[0.0], [0.0]], dtype=torch.float32)
    dones = torch.zeros_like(values)
    importance = torch.ones_like(values)
    advantages = torch.full_like(values, 3.14)

    out = advantage_module.compute_advantage(
        values=values,
        rewards=rewards,
        dones=dones,
        importance_sampling_ratio=importance,
        advantages=advantages,
        gamma=0.9,
        gae_lambda=0.8,
        device=torch.device("cpu"),
    )

    torch.testing.assert_close(out, torch.zeros_like(values))


def test_compute_advantage_uses_cpu_kernel_when_available(monkeypatch: pytest.MonkeyPatch) -> None:
    seen_devices: list[str] = []

    def fake_glp_op(
        values: torch.Tensor,
        rewards: torch.Tensor,
        dones: torch.Tensor,
        importance_sampling_ratio: torch.Tensor,
        advantages: torch.Tensor,
        gamma: float,
        gae_lambda: float,
        vtrace_rho_clip: float,
        vtrace_c_clip: float,
    ) -> None:
        seen_devices.extend(
            tensor.device.type for tensor in (values, rewards, dones, importance_sampling_ratio, advantages)
        )
        advantages.fill_(7.0)

    monkeypatch.setattr(advantage_module, "_ensure_glp_advantage_op_registered", lambda: None)
    monkeypatch.setattr(advantage_module, "_has_glp_advantage_cpu_kernel", lambda: True)
    monkeypatch.setattr(advantage_module, "_run_glp_advantage_op", fake_glp_op)

    values = torch.zeros((2, 4), dtype=torch.float32)
    out = advantage_module.compute_advantage(
        values=values,
        rewards=torch.zeros_like(values),
        dones=torch.zeros_like(values),
        importance_sampling_ratio=torch.ones_like(values),
        advantages=torch.zeros_like(values),
        gamma=0.99,
        gae_lambda=0.95,
        device=torch.device("cpu"),
    )

    assert seen_devices == ["cpu", "cpu", "cpu", "cpu", "cpu"]
    torch.testing.assert_close(out, torch.full_like(values, 7.0))


def test_compute_advantage_raises_when_cuda_kernel_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(advantage_module, "_resolve_backend", lambda _device: "cuda")
    monkeypatch.setattr(advantage_module, "_ensure_glp_advantage_op_registered", lambda: None)
    monkeypatch.setattr(advantage_module, "_has_glp_advantage_cpu_kernel", lambda: True)
    monkeypatch.setattr(advantage_module, "_has_glp_advantage_cuda_kernel", lambda: False)

    values = torch.zeros((2, 4), dtype=torch.float32)
    with pytest.raises(RuntimeError, match="CUDA advantage kernel"):
        advantage_module.compute_advantage(
            values=values,
            rewards=torch.zeros_like(values),
            dones=torch.zeros_like(values),
            importance_sampling_ratio=torch.ones_like(values),
            advantages=torch.zeros_like(values),
            gamma=0.99,
            gae_lambda=0.95,
            device=torch.device("cpu"),
        )


def test_compute_advantage_raises_when_op_registration_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(advantage_module, "_has_glp_advantage_op", lambda: False)
    monkeypatch.setattr(advantage_module.importlib, "import_module", lambda _name: object())

    values = torch.zeros((2, 4), dtype=torch.float32)
    with pytest.raises(RuntimeError, match="torch.ops.glp.compute_puff_advantage"):
        advantage_module.compute_advantage(
            values=values,
            rewards=torch.zeros_like(values),
            dones=torch.zeros_like(values),
            importance_sampling_ratio=torch.ones_like(values),
            advantages=torch.zeros_like(values),
            gamma=0.99,
            gae_lambda=0.95,
            device=torch.device("cpu"),
        )


def test_compute_advantage_validates_input_shapes() -> None:
    values = torch.zeros((2, 4), dtype=torch.float32)
    with pytest.raises(ValueError, match="rewards must match values shape"):
        advantage_module.compute_advantage(
            values=values,
            rewards=torch.zeros((2, 3), dtype=torch.float32),
            dones=torch.zeros_like(values),
            importance_sampling_ratio=torch.ones_like(values),
            advantages=torch.zeros_like(values),
            gamma=0.99,
            gae_lambda=0.95,
            device=torch.device("cpu"),
        )


def test_td_lambda_reverse_scan_matches_reference_on_pytorch_path() -> None:
    delta = torch.tensor([[1.0, 2.0, 3.0], [0.5, -1.0, 4.0]], dtype=torch.float32)
    mask_next = torch.tensor([[1.0, 0.0, 1.0], [1.0, 1.0, 0.0]], dtype=torch.float32)
    gamma_lambda = 0.9

    out = advantage_module.td_lambda_reverse_scan(delta, mask_next, gamma_lambda)
    expected = advantage_module.td_lambda_reverse_scan_pytorch(delta, mask_next, gamma_lambda)

    torch.testing.assert_close(out, expected)


def test_compute_delta_lambda_matches_simple_sum_without_terminals() -> None:
    values = torch.zeros((1, 4), dtype=torch.float32)
    rewards = torch.tensor([[0.0, 1.0, 2.0, 3.0]], dtype=torch.float32)
    dones = torch.zeros_like(values)

    delta_lambda = advantage_module.compute_delta_lambda(
        values=values,
        rewards=rewards,
        dones=dones,
        gamma=1.0,
        gae_lambda=1.0,
    )

    expected = torch.tensor([[6.0, 5.0, 3.0, 0.0]], dtype=torch.float32)
    torch.testing.assert_close(delta_lambda, expected)


def test_compute_delta_lambda_resets_on_done() -> None:
    values = torch.zeros((1, 4), dtype=torch.float32)
    rewards = torch.tensor([[0.0, 1.0, 2.0, 3.0]], dtype=torch.float32)
    dones = torch.tensor([[0.0, 0.0, 1.0, 0.0]], dtype=torch.float32)

    delta_lambda = advantage_module.compute_delta_lambda(
        values=values,
        rewards=rewards,
        dones=dones,
        gamma=1.0,
        gae_lambda=1.0,
    )

    expected = torch.tensor([[3.0, 2.0, 3.0, 0.0]], dtype=torch.float32)
    torch.testing.assert_close(delta_lambda, expected)


def test_compute_delta_lambda_is_differentiable_wrt_values() -> None:
    values = torch.randn((2, 5), dtype=torch.float32, requires_grad=True)
    rewards = torch.randn((2, 5), dtype=torch.float32)
    dones = torch.zeros_like(values)

    delta_lambda = advantage_module.compute_delta_lambda(
        values=values,
        rewards=rewards,
        dones=dones,
        gamma=0.9,
        gae_lambda=0.8,
    )
    delta_lambda.sum().backward()

    assert values.grad is not None
    assert float(values.grad.abs().sum().item()) > 0.0


def test_episode_boundary_mask_includes_truncateds() -> None:
    dones = torch.tensor([[0.0, 1.0, 0.0]], dtype=torch.float32)
    truncateds = torch.tensor([[1.0, 0.0, 0.0]], dtype=torch.float32)

    mask = advantage_module.episode_boundary_mask(dones, truncateds)

    assert torch.equal(mask, torch.tensor([[True, True, False]]))


def test_zero_advantages_on_episode_boundaries_masks_boundaries() -> None:
    advantages = torch.tensor([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=torch.float32)
    dones = torch.tensor([[0.0, 1.0, 0.0], [0.0, 0.0, 0.0]], dtype=torch.float32)
    truncateds = torch.tensor([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], dtype=torch.float32)

    masked = advantage_module.zero_advantages_on_episode_boundaries(
        advantages,
        dones=dones,
        truncateds=truncateds,
    )

    expected = torch.tensor([[1.0, 0.0, 3.0], [0.0, 5.0, 6.0]], dtype=torch.float32)
    torch.testing.assert_close(masked, expected)


def test_normalize_advantage_distributed_matches_local_normalization() -> None:
    advantages = torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.float32)

    out = advantage_module.normalize_advantage_distributed(advantages)
    expected = (advantages - advantages.mean()) / (advantages.std() + 1e-8)

    torch.testing.assert_close(out, expected)


def test_normalize_advantage_distributed_uses_global_stats(monkeypatch: pytest.MonkeyPatch) -> None:
    advantages = torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.float32)
    remote_stats = torch.tensor([2.0, 6.0, 4.0], dtype=advantages.dtype)

    monkeypatch.setattr(advantage_module.torch.distributed, "is_initialized", lambda: True)

    def fake_all_reduce(stats: torch.Tensor, op) -> None:
        _ = op
        stats.add_(remote_stats.to(device=stats.device))

    monkeypatch.setattr(advantage_module.torch.distributed, "all_reduce", fake_all_reduce)

    out = advantage_module.normalize_advantage_distributed(advantages)
    expected_mean = torch.tensor(1.5, dtype=advantages.dtype)
    expected_std = torch.tensor(1.5, dtype=advantages.dtype)
    expected = (advantages - expected_mean) / (expected_std + 1e-8)

    torch.testing.assert_close(out, expected)


def test_discounted_sum_cuda_matches_reference_forward() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    torch.manual_seed(0)
    device = torch.device("cuda")
    time_steps, batch_size, features = 8, 3, 2

    start = torch.randn((batch_size, features), device=device, dtype=torch.float32)
    x = torch.randn((time_steps, batch_size, features, 1), device=device, dtype=torch.float32)
    discounts = torch.sigmoid(torch.randn_like(x))

    discounted_sum_module.prewarm_discounted_sum_cuda()
    out = discounted_sum_module.discounted_sum_cuda(start, x, discounts)
    expected = _discounted_sum_reference(start, x, discounts)

    torch.testing.assert_close(out, expected, rtol=1e-4, atol=1e-4)


def test_discounted_sum_cuda_matches_reference_backward() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    torch.manual_seed(1)
    device = torch.device("cuda")

    start_ref = torch.randn((2, 3), device=device, dtype=torch.float32, requires_grad=True)
    x_ref = torch.randn((7, 2, 3), device=device, dtype=torch.float32, requires_grad=True)
    discounts_ref = torch.sigmoid(torch.randn((7, 2, 3), device=device, dtype=torch.float32)).requires_grad_()
    weights = torch.randn_like(x_ref)

    out_ref = _discounted_sum_reference(start_ref, x_ref, discounts_ref)
    (out_ref * weights).sum().backward()
    grad_start_ref = start_ref.grad.detach().clone()
    grad_x_ref = x_ref.grad.detach().clone()
    grad_discounts_ref = discounts_ref.grad.detach().clone()

    start = start_ref.detach().clone().requires_grad_(True)
    x = x_ref.detach().clone().requires_grad_(True)
    discounts = discounts_ref.detach().clone().requires_grad_(True)

    out = discounted_sum_module.discounted_sum_cuda(start, x, discounts)
    (out * weights).sum().backward()

    torch.testing.assert_close(start.grad, grad_start_ref, rtol=1e-3, atol=1e-2)
    torch.testing.assert_close(x.grad, grad_x_ref, rtol=1e-3, atol=1e-2)
    torch.testing.assert_close(discounts.grad, grad_discounts_ref, rtol=1e-3, atol=1e-2)


def test_discounted_sum_cuda_torch_vmap_requires_folded_inputs() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    device = torch.device("cuda")
    starts = torch.randn((2, 3), device=device, dtype=torch.float32)
    x = torch.randn((2, 5, 3), device=device, dtype=torch.float32)
    discounts = torch.sigmoid(torch.randn_like(x))

    with pytest.raises(RuntimeError, match="folded into native kernel dimensions"):
        torch.vmap(discounted_sum_module.discounted_sum_cuda, in_dims=(0, 0, 0))(starts, x, discounts)


def test_td_lambda_reverse_scan_cuda_matches_pytorch_forward() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    torch.manual_seed(2)
    device = torch.device("cuda")

    delta = torch.randn((8, 64), device=device, dtype=torch.float32)
    mask_next = (torch.rand((8, 64), device=device) > 0.2).to(torch.float32)
    gamma_lambda = 0.97 * 0.95

    out_cuda = advantage_module.td_lambda_reverse_scan_cuda(delta, mask_next, gamma_lambda)
    out_pytorch = advantage_module.td_lambda_reverse_scan_pytorch(delta, mask_next, gamma_lambda)

    torch.testing.assert_close(out_cuda, out_pytorch, rtol=1e-4, atol=1e-4)


def test_td_lambda_reverse_scan_cuda_matches_pytorch_backward() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    torch.manual_seed(3)
    device = torch.device("cuda")

    delta_ref = torch.randn((4, 32), device=device, dtype=torch.float32, requires_grad=True)
    mask_ref = torch.sigmoid(torch.randn((4, 32), device=device, dtype=torch.float32)).requires_grad_()
    weights = torch.randn_like(delta_ref)
    gamma_lambda = 0.91

    out_ref = advantage_module.td_lambda_reverse_scan_pytorch(delta_ref, mask_ref, gamma_lambda)
    (out_ref * weights).sum().backward()
    grad_delta_ref = delta_ref.grad.detach().clone()
    grad_mask_ref = mask_ref.grad.detach().clone()

    delta = delta_ref.detach().clone().requires_grad_(True)
    mask_next = mask_ref.detach().clone().requires_grad_(True)

    out_cuda = advantage_module.td_lambda_reverse_scan_cuda(delta, mask_next, gamma_lambda)
    (out_cuda * weights).sum().backward()

    torch.testing.assert_close(delta.grad, grad_delta_ref, rtol=1e-3, atol=1e-2)
    torch.testing.assert_close(mask_next.grad, grad_mask_ref, rtol=1e-3, atol=1e-2)


def test_td_lambda_reverse_scan_cuda_torch_vmap_requires_folded_inputs() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    device = torch.device("cuda")
    delta = torch.randn((2, 4, 16), device=device, dtype=torch.float32)
    mask_next = torch.sigmoid(torch.randn((2, 4, 16), device=device, dtype=torch.float32))

    with pytest.raises(RuntimeError, match="folded into native kernel dimensions"):
        torch.vmap(
            lambda batch_delta, batch_mask: advantage_module.td_lambda_reverse_scan_cuda(batch_delta, batch_mask, 0.93)
        )(
            delta,
            mask_next,
        )
