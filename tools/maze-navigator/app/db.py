"""SQLite database for persistent storage."""

import json
import sqlite3
from pathlib import Path

_DEFAULT_PATH = Path("state/maze.db")
_db_path: Path = _DEFAULT_PATH


def set_path(path: Path) -> None:
    global _db_path
    _db_path = path


def _connect() -> sqlite3.Connection:
    _db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init() -> None:
    """Create tables if they don't exist."""
    conn = _connect()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS invites (
            token TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL,
            started_at TEXT,
            completed INTEGER NOT NULL DEFAULT 0,
            completed_at TEXT,
            revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            seed INTEGER NOT NULL,
            position_r INTEGER NOT NULL,
            position_c INTEGER NOT NULL,
            gates_unlocked TEXT NOT NULL,
            completed INTEGER NOT NULL DEFAULT 0,
            started_at REAL NOT NULL,
            completed_at REAL,
            in_lobby INTEGER NOT NULL DEFAULT 1,
            has_bucket INTEGER NOT NULL DEFAULT 0,
            bucket_has_water INTEGER NOT NULL DEFAULT 0,
            rope_bucket_fills INTEGER NOT NULL DEFAULT 0
        );
    """)
    conn.close()


# --- Invite operations ---


def create_invite(token: str, name: str, email: str, created_at: str) -> None:
    conn = _connect()
    conn.execute(
        "INSERT INTO invites (token, name, email, created_at) VALUES (?, ?, ?, ?)",
        (token, name, email, created_at),
    )
    conn.commit()
    conn.close()


def get_invite(token: str) -> dict | None:
    conn = _connect()
    row = conn.execute("SELECT * FROM invites WHERE token = ?", (token,)).fetchone()
    conn.close()
    if row is None:
        return None
    return dict(row)


def update_invite(token: str, **kwargs) -> bool:
    conn = _connect()
    sets = ", ".join(f"{k} = ?" for k in kwargs)
    values = list(kwargs.values()) + [token]
    cur = conn.execute(f"UPDATE invites SET {sets} WHERE token = ?", values)
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def list_invites() -> list[dict]:
    conn = _connect()
    rows = conn.execute("SELECT * FROM invites ORDER BY created_at").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# --- Session operations ---


def create_session(token: str, seed: int, position: tuple[int, int], started_at: float) -> None:
    conn = _connect()
    conn.execute(
        """INSERT INTO sessions
           (token, seed, position_r, position_c, gates_unlocked, started_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (token, seed, position[0], position[1], json.dumps([False, False, False]), started_at),
    )
    conn.commit()
    conn.close()


def get_session(token: str) -> dict | None:
    conn = _connect()
    row = conn.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    conn.close()
    if row is None:
        return None
    d = dict(row)
    d["gates_unlocked"] = json.loads(d["gates_unlocked"])
    return d


def save_session(session) -> None:
    """Save mutable session state back to the database."""
    conn = _connect()
    conn.execute(
        """UPDATE sessions SET
           position_r = ?, position_c = ?,
           gates_unlocked = ?,
           completed = ?, completed_at = ?,
           in_lobby = ?,
           has_bucket = ?, bucket_has_water = ?, rope_bucket_fills = ?
           WHERE token = ?""",
        (
            session.position[0],
            session.position[1],
            json.dumps(session.gates_unlocked),
            session.completed,
            session.completed_at,
            session.in_lobby,
            session.has_bucket,
            session.bucket_has_water,
            session.rope_bucket_fills,
            session.token,
        ),
    )
    conn.commit()
    conn.close()
