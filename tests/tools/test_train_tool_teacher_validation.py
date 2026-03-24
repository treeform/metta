from __future__ import annotations

import pytest

import metta.tools.train as train_mod
from metta.rl.loss.eer_kickstarter import EERKickstarterConfig
from metta.rl.loss.kickstarter import KickstarterConfig
from metta.rl.loss.logit_kickstarter import LogitKickstarterConfig
from metta.rl.loss.losses import LossesConfig
from metta.rl.policy_assets import PolicyAssetConfig
from mettagrid.policy.policy import PolicySpec

_TEACHER_LOSS_CONFIGS = (KickstarterConfig, LogitKickstarterConfig, EERKickstarterConfig)


class _FakeDistributed:
    def __init__(self, *, is_master: bool, worker_responses: list[object] | None = None) -> None:
        self._is_master = is_master
        self._worker_responses = list(worker_responses or [])

    def call_on_master_and_broadcast(self, fn):
        if self._is_master:
            return fn()
        assert self._worker_responses, "worker broadcast responses exhausted"
        return self._worker_responses.pop(0)


def _run_teacher_asset_validation(
    monkeypatch: pytest.MonkeyPatch,
    *,
    loss_cfg,
    is_master: bool,
    policy_uri: str,
    policy_spec: PolicySpec,
    policy_spec_calls: list[str] | None = None,
) -> list[str]:
    losses = LossesConfig()
    losses.add_loss("teacher_loss", loss_cfg(teacher="teacher"))
    policy_assets = {
        "teacher": PolicyAssetConfig(
            uri=policy_uri,
            architecture=None,
            checkpoint=False,
            trainable=False,
        )
    }
    if policy_spec_calls is None:
        policy_spec_calls = []

    def fake_policy_spec_from_uri(uri: str) -> PolicySpec:
        policy_spec_calls.append(uri)
        return policy_spec

    monkeypatch.setattr(train_mod, "policy_spec_from_uri", fake_policy_spec_from_uri)

    distributed = _FakeDistributed(
        is_master=is_master,
        worker_responses=[policy_spec.model_dump(mode="python")],
    )

    train_mod._validate_kickstarter_teacher_assets(
        distributed_helper=distributed,
        losses_cfg=losses,
        policy_assets=policy_assets,
    )
    return policy_spec_calls


@pytest.mark.parametrize("loss_cfg", _TEACHER_LOSS_CONFIGS)
@pytest.mark.parametrize("is_master", [True, False])
def test_validate_kickstarter_teacher_assets_rejects_scripted_policy_specs(
    monkeypatch: pytest.MonkeyPatch,
    loss_cfg,
    is_master: bool,
) -> None:
    policy_spec = PolicySpec(class_path="cogames.policy.slanky.SlankyPolicy", data_path=None, init_kwargs={})
    policy_spec_calls: list[str] = []

    with pytest.raises(
        ValueError,
        match="Kickstarter-style teacher losses require a teacher bundle with checkpoint data",
    ):
        _run_teacher_asset_validation(
            monkeypatch,
            loss_cfg=loss_cfg,
            is_master=is_master,
            policy_uri="metta://policy/slanky",
            policy_spec=policy_spec,
            policy_spec_calls=policy_spec_calls,
        )

    assert policy_spec_calls == (["metta://policy/slanky"] if is_master else [])


@pytest.mark.parametrize("loss_cfg", _TEACHER_LOSS_CONFIGS)
@pytest.mark.parametrize("is_master", [True, False])
def test_validate_kickstarter_teacher_assets_accepts_checkpoint_policy_specs(
    monkeypatch: pytest.MonkeyPatch,
    loss_cfg,
    is_master: bool,
) -> None:
    policy_spec = PolicySpec(
        class_path="tests.helpers.fast_train_tool.DummyPolicy",
        data_path="weights.safetensors",
        init_kwargs={},
    )
    policy_spec_calls = _run_teacher_asset_validation(
        monkeypatch,
        loss_cfg=loss_cfg,
        is_master=is_master,
        policy_uri="file://./train_dir/some_run/checkpoints",
        policy_spec=policy_spec,
    )

    assert policy_spec_calls == (["file://./train_dir/some_run/checkpoints"] if is_master else [])
