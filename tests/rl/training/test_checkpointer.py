from __future__ import annotations

from types import SimpleNamespace

import pytest

import metta.rl.training.checkpointer as checkpointer_mod
from metta.rl.training.checkpointer import Checkpointer, CheckpointerConfig
from mettagrid.policy.policy import PolicySpec


class _FakeCheckpointManager:
    def get_latest_checkpoint(self) -> None:
        return None


class _SavingCheckpointManager(_FakeCheckpointManager):
    def __init__(self, uri: str) -> None:
        self.uri = uri
        self.saved_payloads: list[dict[str, object]] = []

    def save_policy_checkpoint(self, *, state_dict, architecture, epoch, optimizer_state, policy_env_interface):
        self.saved_payloads.append(
            {
                "state_dict": state_dict,
                "architecture": architecture,
                "epoch": epoch,
                "optimizer_state": optimizer_state,
                "policy_env_interface": policy_env_interface,
            }
        )
        return self.uri


class _FakeDistributed:
    def __init__(self, *, is_master: bool, worker_responses: list[object] | None = None) -> None:
        self._is_master = is_master
        self._worker_responses = list(worker_responses or [])
        self.config = SimpleNamespace(device="cpu")
        self.broadcasts: list[object] = []

    @property
    def is_distributed(self) -> bool:
        return True

    def is_master(self) -> bool:
        return self._is_master

    def broadcast_from_master(self, obj):
        self.broadcasts.append(obj)
        if self._is_master:
            return obj
        assert self._worker_responses, "worker broadcast responses exhausted"
        return self._worker_responses.pop(0)

    def call_on_master_and_broadcast(self, fn):
        payload = fn() if self._is_master else None
        return self.broadcast_from_master(payload)


class _FakePolicy:
    policy_env_info = SimpleNamespace(name="policy_env_info")

    def state_dict(self):
        return {"weights": 1}


class _FakeWandbRun:
    def __init__(self) -> None:
        self.logged: list[tuple[dict[str, object], int | None]] = []

    def log(self, payload, step=None) -> None:
        self.logged.append((payload, step))


@pytest.mark.parametrize("is_master", [True, False])
def test_distributed_checkpointer_loads_class_only_remote_policy(
    monkeypatch: pytest.MonkeyPatch, is_master: bool
) -> None:
    canonical_uri = "s3://bucket/teacher.zip"
    policy_spec = PolicySpec(class_path="dummy.Policy", data_path=None, init_kwargs={})
    policy_payload = policy_spec.model_dump(mode="python")

    distributed = _FakeDistributed(
        is_master=is_master,
        worker_responses=[canonical_uri, policy_payload],
    )
    checkpointer = Checkpointer(
        config=CheckpointerConfig(epoch_interval=1),
        checkpoint_manager=_FakeCheckpointManager(),
        distributed_helper=distributed,
        policy_architecture=None,
        policy_name="teacher_policy",
    )

    policy_spec_calls: list[str] = []
    ensure_calls: list[dict[str, object]] = []
    initialize_calls: list[tuple[PolicySpec, str | None]] = []
    policy_obj = object()

    monkeypatch.setattr(
        checkpointer_mod,
        "resolve_uri",
        lambda uri: SimpleNamespace(canonical=canonical_uri),
    )

    def fake_policy_spec_from_uri(uri: str, *, device: str = "cpu", remove_downloaded_copy_on_exit: bool = False):
        assert device == "cpu"
        assert not remove_downloaded_copy_on_exit
        policy_spec_calls.append(uri)
        return policy_spec

    def fake_initialize_or_load_policy(policy_env_info, incoming_spec: PolicySpec, device_override: str | None = None):
        initialize_calls.append((incoming_spec, device_override))
        return policy_obj

    monkeypatch.setattr(checkpointer_mod, "policy_spec_from_uri", fake_policy_spec_from_uri)
    monkeypatch.setattr(checkpointer_mod, "initialize_or_load_policy", fake_initialize_or_load_policy)
    monkeypatch.setattr(
        Checkpointer,
        "_ensure_policy_code_available",
        lambda self, **kwargs: ensure_calls.append(kwargs),
    )

    result = checkpointer.load_or_create_policy(SimpleNamespace(), policy_uri="metta://policy/slanky")

    assert result is policy_obj
    assert [call[0].model_dump(mode="python") for call in initialize_calls] == [policy_payload]
    assert [call[1] for call in initialize_calls] == ["cpu"]
    assert ensure_calls == [
        {
            "normalized_uri": canonical_uri,
            "class_path": "dummy.Policy",
            "init_kwargs": {},
        }
    ]
    assert policy_spec_calls == ([canonical_uri] if is_master else [])
    assert checkpointer._latest_policy_uri == (canonical_uri if is_master else None)


def test_non_distributed_checkpointer_resolves_policy_spec_with_load_device(monkeypatch: pytest.MonkeyPatch) -> None:
    canonical_uri = "file://./train_dir/run/checkpoints"
    policy_spec = PolicySpec(class_path="dummy.Policy", data_path=None, init_kwargs={})
    checkpointer = Checkpointer(
        config=CheckpointerConfig(epoch_interval=1),
        checkpoint_manager=_FakeCheckpointManager(),
        distributed_helper=SimpleNamespace(config=SimpleNamespace(device="cpu"), is_distributed=False),
        policy_architecture=None,
        policy_name="teacher_policy",
    )
    policy_obj = object()
    policy_spec_calls: list[tuple[str, str, bool]] = []
    initialize_calls: list[tuple[PolicySpec, str | None]] = []

    monkeypatch.setattr(
        checkpointer_mod,
        "resolve_uri",
        lambda uri: SimpleNamespace(canonical=canonical_uri),
    )

    def fake_policy_spec_from_uri(uri: str, *, device: str = "cpu", remove_downloaded_copy_on_exit: bool = False):
        policy_spec_calls.append((uri, device, remove_downloaded_copy_on_exit))
        return policy_spec

    def fake_initialize_or_load_policy(policy_env_info, incoming_spec: PolicySpec, device_override: str | None = None):
        initialize_calls.append((incoming_spec, device_override))
        return policy_obj

    monkeypatch.setattr(checkpointer_mod, "policy_spec_from_uri", fake_policy_spec_from_uri)
    monkeypatch.setattr(checkpointer_mod, "initialize_or_load_policy", fake_initialize_or_load_policy)

    result = checkpointer.load_or_create_policy(SimpleNamespace(), policy_uri=canonical_uri)

    assert result is policy_obj
    assert policy_spec_calls == [(canonical_uri, "cpu", False)]
    assert initialize_calls == [(policy_spec, "cpu")]
    assert checkpointer._latest_policy_uri == canonical_uri


def test_checkpointer_logs_checkpoint_uri_to_stats_reporter_wandb() -> None:
    checkpoint_uri = "file://./train_dir/run/checkpoints/epoch_3"
    checkpoint_manager = _SavingCheckpointManager(checkpoint_uri)
    wandb_run = _FakeWandbRun()
    checkpointer = Checkpointer(
        config=CheckpointerConfig(epoch_interval=1),
        checkpoint_manager=checkpoint_manager,
        distributed_helper=SimpleNamespace(
            config=SimpleNamespace(device="cpu"),
            is_distributed=False,
        ),
        policy_architecture=SimpleNamespace(),
        policy_getter=_FakePolicy,
        policy_name="learner0",
    )
    checkpointer._context = SimpleNamespace(
        latest_policy_uris={},
        agent_step=123,
        stats_reporter=SimpleNamespace(wandb_run=wandb_run),
    )

    checkpointer._save_policy(epoch=3)

    assert checkpoint_manager.saved_payloads == [
        {
            "state_dict": {"weights": 1},
            "architecture": checkpointer.policy_architecture,
            "epoch": 3,
            "optimizer_state": None,
            "policy_env_interface": _FakePolicy.policy_env_info,
        }
    ]
    assert checkpointer.context.latest_policy_uris == {"learner0": checkpoint_uri}
    assert wandb_run.logged == [
        (
            {
                "checkpoint/latest_uri": checkpoint_uri,
                "checkpoint/latest_epoch": 3.0,
                "checkpoint/learner0/latest_uri": checkpoint_uri,
                "checkpoint/learner0/latest_epoch": 3.0,
            },
            123,
        )
    ]
