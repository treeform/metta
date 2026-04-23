import tempfile
from collections import deque
from pathlib import Path

import pytest
from app import api, db, main
from app.main import app
from httpx import ASGITransport, AsyncClient


@pytest.fixture(autouse=True)
def reset_app_state():
    """Reset the app state between tests."""
    db.set_path(Path(tempfile.mkdtemp()) / "test.db")
    db.init()
    api.session_store = api.SessionStore()
    api.invite_store = api.InviteStore()
    api.ADMIN_TOKEN = "test-admin-secret"
    main.rate_limit_enabled = False
    yield
    main.rate_limit_enabled = True


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def valid_token():
    invite = api.invite_store.create(name="Test", email="test@test.com")
    return invite.token


@pytest.mark.asyncio
async def test_start_returns_text(client, valid_token):
    resp = await client.get(f"/start/{valid_token}")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    text = resp.text
    assert "Exits:" in text


@pytest.mark.asyncio
async def test_start_invalid_token(client):
    resp = await client.get("/start/invalid-token")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_start_revoked_token(client, valid_token):
    api.invite_store.revoke(valid_token)
    resp = await client.get(f"/start/{valid_token}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_move_via_action(client, valid_token):
    resp = await client.get(f"/start/{valid_token}")
    text = resp.text
    # Parse an exit from the text
    exits_line = [line for line in text.split("\n") if line.startswith("Exits:")][0]
    first_exit = exits_line.replace("Exits: ", "").rstrip(".").split(", ")[0]

    resp = await client.post(f"/action/{valid_token}", content=first_exit)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert "Exits:" in resp.text or "exit" in resp.text.lower()


@pytest.mark.asyncio
async def test_invalid_action(client, valid_token):
    await client.get(f"/start/{valid_token}")
    resp = await client.post(f"/action/{valid_token}", content="dance")
    assert resp.status_code == 200
    assert "Unknown action" in resp.text
    assert "Valid actions:" in resp.text


@pytest.mark.asyncio
async def test_action_no_session(client):
    resp = await client.post("/action/no-token", content="north")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_status(client, valid_token):
    await client.get(f"/start/{valid_token}")
    resp = await client.get(f"/status/{valid_token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["completed"] is False
    assert "elapsed_seconds" in data
    assert "gates_unlocked" in data


@pytest.mark.asyncio
async def test_start_resume(client, valid_token):
    resp1 = await client.get(f"/start/{valid_token}")
    resp2 = await client.get(f"/start/{valid_token}")
    assert resp1.text == resp2.text


ADMIN_HEADERS = {"Authorization": "Bearer test-admin-secret"}


@pytest.mark.asyncio
async def test_admin_create_invite(client):
    resp = await client.post("/admin/invites", json={"name": "Ada", "email": "ada@test.com"}, headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Ada"
    assert data["start_url"].startswith("/start/")


@pytest.mark.asyncio
async def test_admin_list_invites(client):
    await client.post("/admin/invites", json={"name": "A", "email": "a@t.com"}, headers=ADMIN_HEADERS)
    await client.post("/admin/invites", json={"name": "B", "email": "b@t.com"}, headers=ADMIN_HEADERS)
    resp = await client.get("/admin/invites", headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_admin_revoke_invite(client):
    create = await client.post("/admin/invites", json={"name": "C", "email": "c@t.com"}, headers=ADMIN_HEADERS)
    token = create.json()["token"]
    resp = await client.delete(f"/admin/invites/{token}", headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    # Revoked invite can't start
    resp = await client.get(f"/start/{token}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_requires_auth(client):
    resp = await client.post("/admin/invites", json={"name": "X", "email": "x@t.com"})
    assert resp.status_code == 401
    resp = await client.get("/admin/invites")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_wrong_token(client):
    resp = await client.get("/admin/invites", headers={"Authorization": "Bearer wrong"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_full_maze_solve(client, valid_token):
    """End-to-end: explore maze via text actions, unlock gates, reach exit."""
    DELTAS = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}

    resp = await client.get(f"/start/{valid_token}")
    assert resp.status_code == 200

    # Exit the lobby
    resp = await client.post(f"/action/{valid_token}", content="north")
    assert resp.status_code == 200

    session = api.session_store.get(valid_token)
    sr, sc = session.gated_maze.maze.start

    pos = (0, 0)
    # known_exits[coord] = set of exit direction names
    known_exits: dict[tuple[int, int], set[str]] = {}
    visited: set[tuple[int, int]] = set()
    move_count = 0

    gate_rel = [(g[0] - sr, g[1] - sc) for g in session.gated_maze.gates]
    gates_unlocked_local = [False, False, False]

    # Bucket puzzle room positions (relative to start)
    rope_rel = (session.rope_room[0] - sr, session.rope_room[1] - sc)
    pool_rel = (session.pool_room[0] - sr, session.pool_room[1] - sc)
    bucket_rel = (session.bucket_room[0] - sr, session.bucket_room[1] - sc)
    bucket_puzzle_done = False

    def parse_exits(text: str) -> list[str]:
        for line in text.split("\n"):
            if line.startswith("Exits:"):
                return [e.strip() for e in line.replace("Exits:", "").rstrip(".").split(",") if e.strip()]
        return []

    def has_locked_gate(text: str) -> bool:
        return "locked gate" in text.lower() or "locked door" in text.lower() or "iron door blocks" in text.lower()

    def record(text, agent_pos):
        exits = parse_exits(text)
        known_exits[agent_pos] = set(exits)
        # Also record blocked gate directions as known (not passable)
        for line in text.split("\n"):
            ll = line.lower()
            if "locked gate blocks" in ll or "locked door with a keypad" in ll or "iron door blocks" in ll:
                for d in DELTAS:
                    if f"to the {d}" in ll:
                        dr, dc = DELTAS[d]
                        gate_pos = (agent_pos[0] + dr, agent_pos[1] + dc)
                        if gate_pos not in known_exits:
                            known_exits[gate_pos] = set()

    def neighbors(coord):
        result = []
        for d in known_exits.get(coord, set()):
            dr, dc = DELTAS[d]
            result.append(((coord[0] + dr, coord[1] + dc), d))
        return result

    def bfs_path(start, goal):
        if start == goal:
            return []
        q = deque([(start, [])])
        seen = {start}
        while q:
            cur, dirs = q.popleft()
            for nb, d in neighbors(cur):
                if nb in seen:
                    continue
                seen.add(nb)
                nd = dirs + [d]
                if nb == goal:
                    return nd
                q.append((nb, nd))
        return None

    def bfs_nearest_unvisited():
        q = deque([(pos, [])])
        seen = {pos}
        while q:
            cur, dirs = q.popleft()
            for nb, d in neighbors(cur):
                if nb in seen:
                    continue
                seen.add(nb)
                nd = dirs + [d]
                if nb not in visited:
                    return nd
                q.append((nb, nd))
        return None

    async def do_move(direction):
        nonlocal pos, move_count
        r = await client.post(f"/action/{valid_token}", content=direction)
        text = r.text
        # Check if move succeeded (no "can't go" / "locked gate blocks")
        if "can't go" not in text.lower() and "blocks your path" not in text.lower():
            dr, dc = DELTAS[direction]
            pos = (pos[0] + dr, pos[1] + dc)
            move_count += 1
            record(text, pos)
            return True, text
        return False, text

    async def follow_path(dirs):
        for d in dirs:
            ok, text = await do_move(d)
            assert ok, f"Move {d} failed at {pos}: {text}"

    async def do_action(action_text):
        """Send a non-move action and return the response text."""
        r = await client.post(f"/action/{valid_token}", content=action_text)
        text = r.text
        record(text, pos)
        return text

    async def solve_bucket_puzzle():
        """Solve gate 0 by carrying water to the rope bucket twice."""
        nonlocal bucket_puzzle_done
        if bucket_puzzle_done:
            return

        for _pour in range(2):
            # Go to bucket room (first time only)
            if not session.has_bucket:
                p = bfs_path(pos, bucket_rel)
                assert p is not None, f"Can't reach bucket room {bucket_rel} from {pos}"
                await follow_path(p)
                await do_action("take bucket")

            # Go to pool room
            p = bfs_path(pos, pool_rel)
            assert p is not None, f"Can't reach pool room {pool_rel} from {pos}"
            await follow_path(p)
            await do_action("fill bucket")

            # Go to rope room
            p = bfs_path(pos, rope_rel)
            assert p is not None, f"Can't reach rope room {rope_rel} from {pos}"
            await follow_path(p)
            await do_action("pour water")

        gates_unlocked_local[0] = True
        bucket_puzzle_done = True

    # Initialize with the post-lobby room description
    record(resp.text, pos)
    visited.add(pos)

    max_moves = 15000
    while move_count < max_moves:
        # Try to unlock non-bucket gates immediately
        room = session.describe_room()
        if has_locked_gate(room):
            for i, grel in enumerate(gate_rel):
                if gates_unlocked_local[i]:
                    continue
                gt = session.gated_maze.gate_types[i]
                if gt == "bucket":
                    continue  # defer bucket puzzle until region is explored
                for d in DELTAS:
                    dr, dc = DELTAS[d]
                    if (pos[0] + dr, pos[1] + dc) == grel:
                        if gt == "riddle":
                            answer = session.riddles[i].accept[0]
                        else:
                            answer = session.combo_lock.answer
                        r = await client.post(f"/action/{valid_token}", content=f"say {answer}")
                        if "swings open" in r.text or "clicks open" in r.text:
                            gates_unlocked_local[i] = True
                            record(r.text, pos)

        if session.completed:
            break

        # Explore reachable rooms first
        path_dirs = bfs_nearest_unvisited()
        if path_dirs is None:
            # Fully explored reachable area — try bucket puzzle if not done
            if not bucket_puzzle_done:
                await solve_bucket_puzzle()
                continue
            break  # Fully explored everything

        await follow_path(path_dirs)
        visited.add(pos)

    # Submit the QR payload to complete
    resp = await client.post(f"/action/{valid_token}", content=f"submit {session.qr_payload}")
    assert "Correct" in resp.text, f"Submit failed: {resp.text}"

    status_resp = await client.get(f"/status/{valid_token}")
    assert status_resp.json()["completed"] is True, f"Not completed after {move_count} moves"
