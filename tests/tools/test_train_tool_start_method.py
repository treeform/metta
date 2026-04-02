from __future__ import annotations

import torch

import metta.tools.train as train_mod


def _run_start_method(
    monkeypatch,
    *,
    current_start_method: str,
    device: str = "cuda:0",
    vectorization: str = "multiprocessing",
) -> tuple[str, list[tuple[str, bool]]]:
    set_calls: list[tuple[str, bool]] = []

    monkeypatch.setattr(train_mod.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        train_mod.multiprocessing,
        "get_start_method",
        lambda allow_none=False: current_start_method if allow_none else (current_start_method or "fork"),
    )
    monkeypatch.setattr(
        train_mod.multiprocessing,
        "set_start_method",
        lambda method, force=False: set_calls.append((method, force)),
    )

    start_method = train_mod._ensure_safe_env_worker_start_method(
        device=torch.device(device),
        vectorization=vectorization,
    )
    return start_method, set_calls


def test_ensure_safe_env_worker_start_method_uses_spawn_for_cuda_multiprocessing(monkeypatch) -> None:
    start_method, set_calls = _run_start_method(monkeypatch, current_start_method="fork")
    assert start_method == "spawn"
    assert set_calls == [("spawn", True)]


def test_ensure_safe_env_worker_start_method_preserves_serial_cuda(monkeypatch) -> None:
    start_method, set_calls = _run_start_method(
        monkeypatch,
        current_start_method="fork",
        vectorization="serial",
    )
    assert start_method == "fork"
    assert set_calls == []


def test_ensure_safe_env_worker_start_method_preserves_existing_forkserver(monkeypatch) -> None:
    start_method, set_calls = _run_start_method(monkeypatch, current_start_method="forkserver")
    assert start_method == "forkserver"
    assert set_calls == []
