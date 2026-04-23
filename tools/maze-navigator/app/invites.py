"""Invite management backed by SQLite."""

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel

from app import db


class Invite(BaseModel):
    token: str
    name: str
    email: str
    created_at: str
    started_at: str | None = None
    completed: bool = False
    completed_at: str | None = None
    revoked: bool = False


class InviteStore:
    def __init__(self, **_kwargs):
        db.init()

    def create(self, name: str, email: str) -> Invite:
        token = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        db.create_invite(token, name, email, created_at)
        return Invite(token=token, name=name, email=email, created_at=created_at)

    def get(self, token: str) -> Invite | None:
        row = db.get_invite(token)
        if row is None:
            return None
        return Invite(
            token=row["token"],
            name=row["name"],
            email=row["email"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            completed=bool(row["completed"]),
            completed_at=row["completed_at"],
            revoked=bool(row["revoked"]),
        )

    def revoke(self, token: str) -> bool:
        return db.update_invite(token, revoked=1)

    def mark_started(self, token: str) -> None:
        db.update_invite(token, started_at=datetime.now(timezone.utc).isoformat())

    def mark_completed(self, token: str) -> None:
        db.update_invite(
            token,
            completed=1,
            completed_at=datetime.now(timezone.utc).isoformat(),
        )

    def list_all(self) -> list[Invite]:
        rows = db.list_invites()
        return [
            Invite(
                token=r["token"],
                name=r["name"],
                email=r["email"],
                created_at=r["created_at"],
                started_at=r["started_at"],
                completed=bool(r["completed"]),
                completed_at=r["completed_at"],
                revoked=bool(r["revoked"]),
            )
            for r in rows
        ]
