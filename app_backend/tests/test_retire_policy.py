from datetime import UTC, datetime
from uuid import uuid4

from metta.app_backend.models.tournament import (
    MembershipAction,
    MembershipChange,
    PoolPlayer,
)
from metta.app_backend.routes.tournament_routes import RetirePolicyRequest, RetirePolicyResponse


def test_retire_sets_retired_flag():
    pp = PoolPlayer(pool_id=uuid4(), policy_version_id=uuid4(), retired=False)
    pp.retired = True
    assert pp.retired is True


def test_membership_change_action_remove():
    change = MembershipChange(
        pool_player_id=uuid4(),
        action=MembershipAction.remove,
        notes="Retired via admin API",
        created_at=datetime.now(UTC),
    )
    assert change.action == MembershipAction.remove
    assert change.notes == "Retired via admin API"


def test_retire_policy_request_model():
    req = RetirePolicyRequest()
    assert req.notes is None

    req_with_notes = RetirePolicyRequest(notes="Policy is outdated")
    assert req_with_notes.notes == "Policy is outdated"


def test_retire_policy_response_model():
    policy_version_id = uuid4()
    resp = RetirePolicyResponse(
        policy_version_id=policy_version_id,
        pools_retired=["entry", "advanced"],
    )
    assert resp.policy_version_id == policy_version_id
    assert resp.pools_retired == ["entry", "advanced"]
