import pytest

from metta.app_backend.credential_tokens import (
    compare_tokens,
    generate_token_pair,
    generate_token_preview,
)
from metta.app_backend.models.credentials import CredentialTokenPrefix


def test_generate_token_pair_default_prefix():
    token, hashed = generate_token_pair()
    assert token != hashed
    assert token.startswith("usr_")


def test_generate_token_pair_player_prefix():
    token, hashed = generate_token_pair(prefix=CredentialTokenPrefix.PLAYER)
    assert token != hashed
    assert token.startswith("ply_")


def test_generate_token_pair_failure():
    with pytest.raises(ValueError):
        generate_token_pair("UNKNOWNPREFIX")  # pyright: ignore[reportArgumentType]


def test_generate_token_preview():
    token, _ = generate_token_pair()
    preview = generate_token_preview(token)
    assert preview == f"usr_....{token[-5:]}"


def test_compare_tokens():
    token_other, _ = generate_token_pair()
    token, hashed = generate_token_pair()

    result = compare_tokens(token, hashed)
    assert result

    result = compare_tokens(token_other, hashed)
    assert not result
