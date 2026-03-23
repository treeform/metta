import metta.rl.training.distributed_helper as distributed_helper_mod
from metta.rl.system_config import SystemConfig
from metta.rl.training.distributed_helper import DistributedHelper


def test_distributed_helper_resolves_bare_cuda_to_local_rank(monkeypatch) -> None:
    monkeypatch.setenv("WORLD_SIZE", "4")
    monkeypatch.setenv("RANK", "2")
    monkeypatch.setenv("LOCAL_RANK", "2")
    monkeypatch.setattr(distributed_helper_mod.torch.distributed, "is_initialized", lambda: False)
    monkeypatch.setattr(distributed_helper_mod.torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(distributed_helper_mod.torch.distributed, "init_process_group", lambda **_: None)
    monkeypatch.setattr(distributed_helper_mod.torch.distributed, "get_rank", lambda: 2)
    monkeypatch.setattr(distributed_helper_mod.torch.distributed, "get_world_size", lambda: 4)

    seen_devices: list[str] = []
    monkeypatch.setattr(
        distributed_helper_mod.torch.cuda,
        "set_device",
        lambda device: seen_devices.append(str(device)),
    )

    helper = DistributedHelper(SystemConfig(device="cuda"))

    assert seen_devices == ["cuda:2"]
    assert helper.config.device == "cuda:2"
    assert helper.config.local_rank == 2
