import tempfile
from pathlib import Path

import pytest
from app import db
from app.invites import InviteStore


@pytest.fixture(autouse=True)
def _use_temp_db():
    db.set_path(Path(tempfile.mkdtemp()) / "test.db")
    db.init()


@pytest.fixture
def invite_store():
    return InviteStore()


def test_create_invite(invite_store):
    invite = invite_store.create(name="Jane Doe", email="jane@example.com")
    assert invite.name == "Jane Doe"
    assert invite.email == "jane@example.com"
    assert invite.token is not None
    assert len(invite.token) > 0
    assert invite.started_at is None
    assert invite.revoked is False


def test_get_invite(invite_store):
    created = invite_store.create(name="Jane", email="j@x.com")
    fetched = invite_store.get(created.token)
    assert fetched is not None
    assert fetched.token == created.token


def test_get_nonexistent(invite_store):
    assert invite_store.get("no-such-token") is None


def test_revoke_invite(invite_store):
    invite = invite_store.create(name="Jane", email="j@x.com")
    invite_store.revoke(invite.token)
    fetched = invite_store.get(invite.token)
    assert fetched.revoked is True


def test_list_invites(invite_store):
    invite_store.create(name="A", email="a@x.com")
    invite_store.create(name="B", email="b@x.com")
    all_invites = invite_store.list_all()
    assert len(all_invites) == 2


def test_persistence():
    store1 = InviteStore()
    store1.create(name="Jane", email="j@x.com")
    store2 = InviteStore()
    assert len(store2.list_all()) == 1


def test_mark_started(invite_store):
    invite = invite_store.create(name="Jane", email="j@x.com")
    invite_store.mark_started(invite.token)
    fetched = invite_store.get(invite.token)
    assert fetched.started_at is not None


def test_mark_completed(invite_store):
    invite = invite_store.create(name="Jane", email="j@x.com")
    invite_store.mark_completed(invite.token)
    fetched = invite_store.get(invite.token)
    assert fetched.completed is True
    assert fetched.completed_at is not None
