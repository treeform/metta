import hashlib
import os
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app.invites import InviteStore
from app.session import SessionStore

router = APIRouter()

session_store = SessionStore()
invite_store = InviteStore()

ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")


def _check_admin(request: Request):
    if not ADMIN_TOKEN:
        raise HTTPException(status_code=503, detail="Admin API not configured")
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid admin token")


@router.get("/start/{token}", response_class=PlainTextResponse)
def start(token: str):
    """Start or resume a maze session."""
    invite = invite_store.get(token)
    if invite is None or invite.revoked:
        raise HTTPException(status_code=404, detail="Invalid or revoked invite")

    session = session_store.get(token)
    if session is not None:
        return session.describe_room()

    seed = int(hashlib.sha256(token.encode()).hexdigest()[:8], 16)
    session = session_store.create(token, seed=seed)
    invite_store.mark_started(token)

    return session.describe_room()


@router.post("/action/{token}", response_class=PlainTextResponse)
async def action(token: str, request: Request):
    """Perform an action in the maze."""
    session = session_store.get(token)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    body = (await request.body()).decode().strip()
    result = session.handle_action(body)

    session_store.save(session)
    if session.completed:
        invite_store.mark_completed(token)

    return result


@router.get("/status/{token}")
def status(token: str):
    """Get session status."""
    session = session_store.get(token)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    elapsed = time.time() - session.started_at
    return {
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(session.started_at)),
        "elapsed_seconds": round(elapsed, 1),
        "completed": session.completed,
        "gates_unlocked": sum(session.gates_unlocked),
    }


# ---------- Admin API ----------


class CreateInviteRequest(BaseModel):
    name: str
    email: str


@router.post("/admin/invites")
def admin_create_invite(body: CreateInviteRequest, request: Request):
    _check_admin(request)
    invite = invite_store.create(name=body.name, email=body.email)
    return {
        "token": invite.token,
        "name": invite.name,
        "email": invite.email,
        "start_url": f"/start/{invite.token}",
    }


@router.get("/admin/invites")
def admin_list_invites(request: Request):
    _check_admin(request)
    return [inv.model_dump() for inv in invite_store.list_all()]


@router.delete("/admin/invites/{token}")
def admin_revoke_invite(token: str, request: Request):
    _check_admin(request)
    if not invite_store.revoke(token):
        raise HTTPException(status_code=404, detail="Invite not found")
    return {"revoked": token}
