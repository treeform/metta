"""Pure validation tests for SubmitAssayRunRequest — no DB needed."""

import uuid

import pytest
from pydantic import ValidationError

from metta.app_backend.routes.assay_routes import SubmitAssayRunRequest


def test_submit_request_accepts_valid_mission_set() -> None:
    req = SubmitAssayRunRequest(policy_version_id=uuid.uuid4(), mission_set="cvc_evals")
    assert req.mission_set == "cvc_evals"


def test_submit_request_rejects_unknown_mission_set() -> None:
    with pytest.raises(ValidationError, match="Unknown mission set"):
        SubmitAssayRunRequest(policy_version_id=uuid.uuid4(), mission_set="bogus")


def test_submit_request_rejects_zero_episodes() -> None:
    with pytest.raises(ValidationError, match="greater than 0"):
        SubmitAssayRunRequest(policy_version_id=uuid.uuid4(), episodes=0)


def test_submit_request_rejects_negative_max_steps() -> None:
    with pytest.raises(ValidationError, match="greater than 0"):
        SubmitAssayRunRequest(policy_version_id=uuid.uuid4(), max_steps=-1)


def test_submit_request_defaults() -> None:
    req = SubmitAssayRunRequest(policy_version_id=uuid.uuid4())
    assert req.mission_set == "cvc_evals"
    assert req.episodes == 3
    assert req.max_steps == 10000
    assert req.name is None
    assert req.compat_version is None
