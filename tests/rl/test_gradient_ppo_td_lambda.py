import pytest
import torch

import metta.rl.advantage as advantage_module
from metta.rl.advantage import compute_delta_lambda, td_lambda_reverse_scan_cuda, td_lambda_reverse_scan_pytorch


def test_td_lambda_error_matches_simple_sum_without_terminals() -> None:
    values = torch.zeros((1, 4), dtype=torch.float32)
    rewards = torch.tensor([[0.0, 1.0, 2.0, 3.0]], dtype=torch.float32)
    dones = torch.zeros_like(values)

    delta_lambda = compute_delta_lambda(
        values=values,
        rewards=rewards,
        dones=dones,
        gamma=1.0,
        gae_lambda=1.0,
    )

    expected = torch.tensor([[6.0, 5.0, 3.0, 0.0]], dtype=torch.float32)
    torch.testing.assert_close(delta_lambda, expected)


def test_td_lambda_error_resets_on_done() -> None:
    values = torch.zeros((1, 4), dtype=torch.float32)
    rewards = torch.tensor([[0.0, 1.0, 2.0, 3.0]], dtype=torch.float32)
    dones = torch.tensor([[0.0, 0.0, 1.0, 0.0]], dtype=torch.float32)

    delta_lambda = compute_delta_lambda(
        values=values,
        rewards=rewards,
        dones=dones,
        gamma=1.0,
        gae_lambda=1.0,
    )

    expected = torch.tensor([[3.0, 2.0, 3.0, 0.0]], dtype=torch.float32)
    torch.testing.assert_close(delta_lambda, expected)


def test_td_lambda_error_is_differentiable_wrt_values() -> None:
    values = torch.randn((2, 5), dtype=torch.float32, requires_grad=True)
    rewards = torch.randn((2, 5), dtype=torch.float32)
    dones = torch.zeros_like(values)

    delta_lambda = compute_delta_lambda(
        values=values,
        rewards=rewards,
        dones=dones,
        gamma=0.9,
        gae_lambda=0.8,
    )
    loss = delta_lambda.sum()
    loss.backward()

    assert values.grad is not None
    assert float(values.grad.abs().sum().item()) > 0.0


def test_td_lambda_reverse_scan_cuda_matches_pytorch() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")

    device = torch.device("cuda")
    torch.manual_seed(0)

    batch_size = 8
    time_steps = 64
    delta = torch.randn((batch_size, time_steps), device=device, dtype=torch.float32)
    mask_next = (torch.rand((batch_size, time_steps), device=device) > 0.2).to(torch.float32)
    gamma_lambda = 0.97 * 0.95

    out_cuda = td_lambda_reverse_scan_cuda(delta, mask_next, gamma_lambda)
    out_pytorch = td_lambda_reverse_scan_pytorch(delta, mask_next, gamma_lambda)

    torch.testing.assert_close(out_cuda, out_pytorch, rtol=1e-4, atol=1e-4)


def test_ensure_pufferlib_advantage_op_registered_imports_pufferlib_c(monkeypatch: pytest.MonkeyPatch) -> None:
    state = {"has_cpu_kernel": False}
    calls: list[str] = []

    monkeypatch.setattr(advantage_module, "_has_pufferlib_advantage_cpu_kernel", lambda: state["has_cpu_kernel"])
    monkeypatch.setattr(advantage_module, "_has_pufferlib_advantage_cuda_kernel", lambda: False)

    def fake_import_module(name: str) -> object:
        calls.append(name)
        state["has_cpu_kernel"] = True
        return object()

    monkeypatch.setattr(advantage_module.importlib, "import_module", fake_import_module)

    advantage_module._ensure_pufferlib_advantage_op_registered()

    assert calls == ["pufferlib._C"]


def test_ensure_pufferlib_advantage_op_registered_raises_when_registration_still_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(advantage_module, "_has_pufferlib_advantage_cpu_kernel", lambda: False)
    monkeypatch.setattr(advantage_module, "_has_pufferlib_advantage_cuda_kernel", lambda: False)
    monkeypatch.setattr(advantage_module.importlib, "import_module", lambda _name: object())

    with pytest.raises(RuntimeError, match="pufferlib Torch op registration missing"):
        advantage_module._ensure_pufferlib_advantage_op_registered()


def test_compute_advantage_raises_clear_error_when_cuda_kernel_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(advantage_module, "_ensure_pufferlib_advantage_op_registered", lambda: None)
    monkeypatch.setattr(advantage_module, "_has_pufferlib_advantage_cuda_kernel", lambda: False)
    monkeypatch.setattr(advantage_module.torch.version, "hip", None, raising=False)

    zeros = torch.zeros((2, 4), dtype=torch.float32)
    ones = torch.ones((2, 4), dtype=torch.float32)

    with pytest.raises(RuntimeError, match="built without its CUDA advantage kernel"):
        advantage_module.compute_advantage(
            values=zeros,
            rewards=zeros,
            dones=zeros,
            importance_sampling_ratio=ones,
            advantages=zeros.clone(),
            gamma=0.99,
            gae_lambda=0.95,
            device=torch.device("cuda:0"),
        )
