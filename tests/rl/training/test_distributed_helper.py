from __future__ import annotations

from typing import Any

import pytest
import torch

from metta.rl.system_config import SystemConfig
from metta.rl.training.distributed_helper import DistributedHelper


@pytest.mark.parametrize(
    ("device", "expected_device"),
    [
        ("cuda", "cuda:2"),
        ("cuda:0", "cuda:2"),
        ("cuda:3", "cuda:2"),
    ],
)
def test_distributed_helper_uses_local_rank_cuda_device(
    monkeypatch: pytest.MonkeyPatch, device: str, expected_device: str
) -> None:
    monkeypatch.setenv("LOCAL_RANK", "2")
    monkeypatch.setenv("WORLD_SIZE", "4")
    monkeypatch.setenv("RANK", "2")

    monkeypatch.setattr(DistributedHelper, "_setup_torch_optimizations", lambda self: None)
    monkeypatch.setattr("torch.distributed.is_initialized", lambda: False)

    captured: dict[str, Any] = {}

    def fake_init_process_group(**kwargs: Any) -> None:
        captured["init_process_group"] = kwargs

    def fake_set_device(resolved_device: str | torch.device) -> None:
        captured["set_device"] = resolved_device

    monkeypatch.setattr("torch.distributed.init_process_group", fake_init_process_group)
    monkeypatch.setattr("torch.distributed.get_rank", lambda: 2)
    monkeypatch.setattr("torch.distributed.get_world_size", lambda: 4)
    monkeypatch.setattr("torch.cuda.set_device", fake_set_device)

    system_cfg = SystemConfig(device=device)
    helper = DistributedHelper(system_cfg)

    assert captured["init_process_group"]["world_size"] == 4
    assert captured["init_process_group"]["rank"] == 2
    assert captured["init_process_group"]["device_id"] == torch.device(expected_device)
    assert captured["set_device"] == torch.device(expected_device)
    assert helper.config.device == expected_device
    assert system_cfg.device == expected_device
    assert helper.config.local_rank == 2
    assert helper.config.rank == 2
    assert helper.config.world_size == 4
    assert helper.config.distributed is True
