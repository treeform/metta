from datetime import UTC, datetime

from pydantic import BaseModel
from sqlmodel import col, select

from metta.app_backend.credential_tokens import get_token_hash
from metta.app_backend.database import get_db, with_db
from metta.app_backend.models.credentials import Credential, CredentialAccessMode, CredentialSubjectType
from metta.app_backend.user_data import load_user_id


class CredentialUser(BaseModel):
    id: str
    email: str
    is_softmax_team_member: bool


@with_db
async def get_user_credential_user(token: str) -> CredentialUser | None:
    hashed_token = get_token_hash(token)
    now = datetime.now(UTC)
    session = get_db()
    credential = (
        await session.execute(
            select(Credential)
            .where(Credential.token_hash == hashed_token)
            .where(Credential.subject_type == CredentialSubjectType.USER)
            .where(col(Credential.revoked_at).is_(None))
            .where(col(Credential.expires_at).is_(None) | (col(Credential.expires_at) > now))
        )
    ).scalar_one_or_none()

    if credential is None:
        return None

    owner = await load_user_id(credential.owner_user_id, include_sensitive=True)
    return CredentialUser(
        id=credential.subject_id,
        email="" if owner is None or owner.email is None else owner.email,
        is_softmax_team_member=(
            credential.access_mode == CredentialAccessMode.INHERIT_OWNER
            and owner is not None
            and owner.is_softmax_team_member is True
        ),
    )
