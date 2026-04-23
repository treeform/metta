"""Tests for session state management."""

import tempfile
from pathlib import Path

import pytest
from app import db
from app.session import SessionStore


@pytest.fixture(autouse=True)
def _use_temp_db():
    db.set_path(Path(tempfile.mkdtemp()) / "test.db")
    db.init()


def test_create_session():
    store = SessionStore()
    session = store.create("test-token-123", seed=42)
    assert session.token == "test-token-123"
    assert session.position == session.gated_maze.maze.start
    assert session.completed is False


def test_get_session():
    store = SessionStore()
    store.create("token-1", seed=42)
    session = store.get("token-1")
    assert session is not None
    assert session.token == "token-1"


def test_get_nonexistent_session():
    store = SessionStore()
    assert store.get("nonexistent") is None


def test_describe_room():
    store = SessionStore()
    session = store.create("token-1", seed=42)
    desc = session.describe_room()
    assert "Exits:" in desc
    assert isinstance(desc, str)


def test_move_via_action():
    store = SessionStore()
    session = store.create("token-1", seed=42)
    # Leave the lobby first
    assert session.in_lobby
    session.handle_action("north")
    assert not session.in_lobby
    start = session.position
    exits = session.get_exits()
    assert len(exits) > 0
    result = session.handle_action(exits[0])
    assert session.position != start
    assert "Exits:" in result or "exit" in result.lower()


def test_invalid_action():
    store = SessionStore()
    session = store.create("token-1", seed=42)
    result = session.handle_action("dance")
    assert "Unknown action" in result
    assert "Valid actions:" in result


def test_valid_actions_include_exits():
    store = SessionStore()
    session = store.create("token-1", seed=42)
    actions = session.valid_actions()
    exits = session.get_exits()
    for e in exits:
        assert e in actions


def test_bucket_puzzle():
    store = SessionStore()
    session = store.create("token-1", seed=42)
    session.in_lobby = False

    # Verify bucket puzzle rooms were placed
    assert session.rope_room != (0, 0)
    assert session.pool_room != (0, 0)
    assert session.bucket_room != (0, 0)
    assert session.gate0_direction in ("north", "south", "east", "west")
    assert session.gated_maze.gate_types[0] == "bucket"

    # Move to bucket room and take it
    session.position = session.bucket_room
    desc = session.describe_room()
    assert "bucket" in desc.lower()
    result = session.handle_action("take bucket")
    assert "pick up" in result.lower()
    assert session.has_bucket

    # Move to pool and fill
    session.position = session.pool_room
    desc = session.describe_room()
    assert "pool" in desc.lower()
    result = session.handle_action("fill bucket")
    assert "fill" in result.lower()
    assert session.bucket_has_water

    # Move to rope room and pour — first time
    session.position = session.rope_room
    desc = session.describe_room()
    assert "bucket" in desc.lower() and "rope" in desc.lower()
    result = session.handle_action("pour water")
    assert "not enough" in result.lower()
    assert session.rope_bucket_fills == 1
    assert not session.gates_unlocked[0]

    # Pull rope gives a hint
    result = session.handle_action("pull rope")
    assert "slams shut" in result.lower()

    # Fill again and pour again
    session.position = session.pool_room
    session.handle_action("fill bucket")
    session.position = session.rope_room
    result = session.handle_action("pour water")
    assert "open" in result.lower()
    assert session.rope_bucket_fills == 2
    assert session.gates_unlocked[0]
