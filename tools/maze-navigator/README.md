# Maze Navigator

Technical screening challenge. Candidates receive a token URL and must write code to navigate a procedurally generated 49x49 maze served as a Zork-style text adventure over a REST API.

## What it tests

- **BFS/DFS**: maze is too large to solve by hand
- **Environmental puzzle**: bucket/water/rope mechanism blocks one gate
- **Riddle recognition**: text riddles gate a passage (LLM-solvable)
- **Brute-force**: combination lock with constraints that require enumeration
- **Pattern recognition**: room lighting encodes a QR code across the full map; completing the challenge requires submitting the decoded QR payload

## API

Plain text request/response. Three endpoints:

- `GET /start/{token}` — start or resume a session
- `POST /action/{token}` (text body) — move, interact, or submit answer
- `GET /status/{token}` — elapsed time and completion status (JSON)

## Admin API

Protected by `Authorization: Bearer $ADMIN_TOKEN`:

- `POST /admin/invites` — create invite (`{"name": "...", "email": "..."}`)
- `GET /admin/invites` — list all invites
- `DELETE /admin/invites/{token}` — revoke an invite

## Running locally

```bash
uv sync
uv run uvicorn app.main:app --reload
```

## Tests

```bash
uv run pytest -v
```
