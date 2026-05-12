from unittest.mock import patch

import pytest

from metta.app_backend.auth import AuthContext
from metta.app_backend.user_data import Ownable, UserRow, _user_info_cache, fill_user_data, load_all_users


@pytest.fixture(autouse=True)
def _clear_cache():
    _user_info_cache.clear()


ALICE = UserRow(id="u1", name="Alice", email="alice@softmax.com", is_softmax_team_member=True)
BOB = UserRow(id="u2", name="Bob", email="bob@example.com", is_softmax_team_member=False)

SOFTMAX_USER = AuthContext(id="u1", email="admin@softmax.com", is_softmax_team_member=True)
REGULAR_USER = AuthContext(id="u2", email="user@example.com", is_softmax_team_member=False)


@pytest.fixture
def mock_query():
    """Patch _query_users to return test data without hitting the DB."""
    data = {"u1": ALICE, "u2": BOB}

    async def fake_query(user_ids=None, *, read_only=True):
        if user_ids is None:
            return dict(data)
        return {uid: data[uid] for uid in user_ids if uid in data}

    with patch("metta.app_backend.user_data._query_users", side_effect=fake_query) as mock:
        yield mock


@pytest.mark.asyncio
async def test_softmax_user_sees_sensitive_fields(mock_query):
    entities = [Ownable(user_id="u1"), Ownable(user_id="u2")]
    await fill_user_data(entities, current_user=SOFTMAX_USER)

    assert entities[0].user == UserRow(id="u1", name="Alice", email="alice@softmax.com", is_softmax_team_member=True)
    assert entities[1].user == UserRow(id="u2", name="Bob", email="bob@example.com", is_softmax_team_member=False)


@pytest.mark.asyncio
async def test_regular_user_hides_sensitive_fields(mock_query):
    entities = [Ownable(user_id="u1")]
    await fill_user_data(entities, current_user=REGULAR_USER)

    assert entities[0].user is not None
    assert entities[0].user.name == "Alice"
    assert entities[0].user.email is None
    assert entities[0].user.is_softmax_team_member is None


@pytest.mark.asyncio
async def test_no_current_user_hides_sensitive_fields(mock_query):
    entities = [Ownable(user_id="u1")]
    await fill_user_data(entities, current_user=None)

    assert entities[0].user is not None
    assert entities[0].user.name == "Alice"
    assert entities[0].user.email is None
    assert entities[0].user.is_softmax_team_member is None


@pytest.mark.asyncio
async def test_empty_entities(mock_query):
    await fill_user_data([])
    mock_query.assert_not_called()


@pytest.mark.asyncio
async def test_unknown_user_id(mock_query):
    entities = [Ownable(user_id="unknown-id")]
    await fill_user_data(entities, current_user=SOFTMAX_USER)
    assert entities[0].user is None


@pytest.mark.asyncio
async def test_deduplicates_user_ids(mock_query):
    entities = [Ownable(user_id="u1"), Ownable(user_id="u1"), Ownable(user_id="u1")]
    await fill_user_data(entities, current_user=SOFTMAX_USER)
    assert all(e.user is not None and e.user.name == "Alice" for e in entities)


@pytest.mark.asyncio
async def test_caching(mock_query):
    entities = [Ownable(user_id="u1")]
    await fill_user_data(entities, current_user=SOFTMAX_USER)
    assert mock_query.call_count == 1

    entities2 = [Ownable(user_id="u1")]
    await fill_user_data(entities2, current_user=SOFTMAX_USER)
    assert mock_query.call_count == 1


@pytest.mark.asyncio
async def test_load_all_users(mock_query):
    users = await load_all_users()
    assert len(users) == 2
    assert UserRow(id="u1", name="Alice", email="alice@softmax.com", is_softmax_team_member=True) in users
    assert UserRow(id="u2", name="Bob", email="bob@example.com", is_softmax_team_member=False) in users
