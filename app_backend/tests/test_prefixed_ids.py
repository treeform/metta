import pytest

from metta.app_backend.models.players import PlayerId


def test_player_id_validate_accepts_prefixed_uuid() -> None:
    player_id = PlayerId.validate("ply_123e4567-e89b-12d3-a456-426614174000")

    assert player_id == "ply_123e4567-e89b-12d3-a456-426614174000"


def test_player_id_validate_rejects_wrong_prefix() -> None:
    with pytest.raises(ValueError, match="expected value starting with 'ply_'"):
        PlayerId.validate("usr_123e4567-e89b-12d3-a456-426614174000")


def test_player_id_generated_expr_uses_domain() -> None:
    assert PlayerId.generated_expr() == "('ply_' || id::text)::player_id"
