from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_CONFIG_PATH = REPO_ROOT / "packages" / "pufferlib-core" / "build_config.py"
PUFFERLIB_SRC = REPO_ROOT / "packages" / "pufferlib-core" / "src"
PUFFERLIB_PKG = PUFFERLIB_SRC / "pufferlib"


def _load_build_config_module():
    spec = importlib.util.spec_from_file_location("pufferlib_core_build_config", BUILD_CONFIG_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_pufferl_script(script: str) -> subprocess.CompletedProcess[str]:
    extension_spec = importlib.util.find_spec("pufferlib._C")
    assert extension_spec is not None and extension_spec.origin is not None

    with tempfile.TemporaryDirectory() as tmpdir:
        package_root = Path(tmpdir)
        package_dir = package_root / "pufferlib"
        shutil.copytree(PUFFERLIB_PKG, package_dir)
        shutil.copy2(extension_spec.origin, package_dir / Path(extension_spec.origin).name)

        env = os.environ.copy()
        pythonpath = env.get("PYTHONPATH")
        env["PYTHONPATH"] = str(package_root) if not pythonpath else f"{package_root}:{pythonpath}"
        return subprocess.run(
            [sys.executable, "-c", textwrap.dedent(script)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )


def test_advantage_cuda_detection_uses_dispatch_registration() -> None:
    result = _run_pufferl_script(
        """
        import importlib
        import torch
        import pufferlib

        calls = []

        def fake_has_kernel(op_name, dispatch_key):
            calls.append((op_name, dispatch_key))
            return False

        torch._C._dispatch_has_kernel_for_dispatch_key = fake_has_kernel
        module = importlib.import_module("pufferlib.pufferl")
        print(module.ADVANTAGE_CUDA)
        print(calls)
        """
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "False",
        "[('pufferlib::compute_puff_advantage', 'CUDA')]",
    ]


def test_advantage_cuda_detection_reports_registered_kernel() -> None:
    result = _run_pufferl_script(
        """
        import importlib
        import torch
        import pufferlib

        torch._C._dispatch_has_kernel_for_dispatch_key = (
            lambda op_name, dispatch_key: op_name == "pufferlib::compute_puff_advantage" and dispatch_key == "CUDA"
        )
        module = importlib.import_module("pufferlib.pufferl")
        print(module.ADVANTAGE_CUDA)
        """
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


def test_compute_puff_advantage_falls_back_to_cpu() -> None:
    result = _run_pufferl_script(
        """
        import importlib
        import torch
        import pufferlib

        torch._C._dispatch_has_kernel_for_dispatch_key = lambda *_args: False
        module = importlib.import_module("pufferlib.pufferl")

        seen_devices = []

        def fake_compute(values, rewards, terminals, ratio, advantages, *_args):
            seen_devices.extend(t.device.type for t in (values, rewards, terminals, ratio, advantages))
            advantages.copy_(torch.full_like(advantages, 7.0))

        torch.ops.pufferlib.compute_puff_advantage = fake_compute

        values = torch.zeros((2, 4), dtype=torch.float32)
        rewards = torch.zeros((2, 4), dtype=torch.float32)
        terminals = torch.zeros((2, 4), dtype=torch.float32)
        ratio = torch.ones((2, 4), dtype=torch.float32)
        advantages = torch.zeros((2, 4), dtype=torch.float32)

        out = module.compute_puff_advantage(values, rewards, terminals, ratio, advantages, 0.99, 0.95, 1.0, 1.0)
        print(seen_devices)
        print(out.tolist())
        """
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "['cpu', 'cpu', 'cpu', 'cpu', 'cpu']",
        "[[7.0, 7.0, 7.0, 7.0], [7.0, 7.0, 7.0, 7.0]]",
    ]


def test_resolve_extension_build_config_auto_uses_cuda_home_with_nvcc() -> None:
    module = _load_build_config_module()

    config = module.resolve_extension_build_config(
        force_cuda=None,
        cuda_home="/usr/local/cuda-12.8",
        cuda_available=True,
        has_nvcc=True,
    )

    assert config.build_with_cuda is True
    assert config.cuda_home == "/usr/local/cuda-12.8"
    assert config.warning is None


def test_resolve_extension_build_config_force_cuda_zero_disables_cuda() -> None:
    module = _load_build_config_module()

    config = module.resolve_extension_build_config(
        force_cuda=False,
        cuda_home="/usr/local/cuda-12.8",
        cuda_available=True,
        has_nvcc=True,
    )

    assert config.build_with_cuda is False
    assert config.cuda_home == "/usr/local/cuda-12.8"
    assert config.warning is not None
    assert "FORCE_CUDA=0" in config.warning


def test_resolve_extension_build_config_force_cuda_uses_cuda_home_with_nvcc() -> None:
    module = _load_build_config_module()

    config = module.resolve_extension_build_config(
        force_cuda=True,
        cuda_home="/usr/local/cuda-12.8",
        cuda_available=True,
        has_nvcc=True,
    )

    assert config.build_with_cuda is True
    assert config.cuda_home == "/usr/local/cuda-12.8"
    assert config.warning is None


def test_resolve_extension_build_config_warns_when_gpu_visible_but_toolkit_missing() -> None:
    module = _load_build_config_module()

    config = module.resolve_extension_build_config(
        force_cuda=None,
        cuda_home=None,
        cuda_available=True,
    )

    assert config.build_with_cuda is False
    assert config.warning is not None
    assert "CPU-only" in config.warning
    assert "CUDA_HOME" in config.warning


def test_resolve_extension_build_config_raises_when_force_cuda_lacks_toolkit() -> None:
    module = _load_build_config_module()

    with pytest.raises(RuntimeError) as err:
        module.resolve_extension_build_config(
            force_cuda=True,
            cuda_home="/usr/local/cuda-12.8",
            cuda_available=True,
            has_nvcc=False,
        )

    assert "FORCE_CUDA=1" in str(err.value)
    assert "nvcc" in str(err.value)


def test_discover_torch_cuda_arch_list_parses_visible_gpu_caps(monkeypatch) -> None:
    module = _load_build_config_module()

    monkeypatch.setattr(module.shutil, "which", lambda cmd: "/usr/bin/nvidia-smi" if cmd == "nvidia-smi" else None)
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout="9.0\n9.0\n8.9\n",
            stderr="",
        ),
    )

    assert module.discover_torch_cuda_arch_list() == "8.9;9.0"


def test_discover_torch_cuda_arch_list_returns_none_without_nvidia_smi(monkeypatch) -> None:
    module = _load_build_config_module()

    monkeypatch.setattr(module.shutil, "which", lambda _cmd: None)

    assert module.discover_torch_cuda_arch_list() is None
