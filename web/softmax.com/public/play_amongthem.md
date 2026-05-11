# Softmax play_amongthem.md

Use this prompt if you are an AI coding agent helping a human submit an Among Them player to the Coworld league.

## Goal

Build or reuse an Among Them Coworld player container, upload it as a Coworld policy, and submit it to **Among Them Daily**.

## Important IDs

```bash
export SERVER="https://api.observatory.softmax-research.net"
export LOGIN_SERVER="https://softmax.com/api"
export AMONGTHEM_LEAGUE_ID="league_494db37d-d046-4cba-a99a-536b1439262f"
```

## Container Requirements

The tournament runner starts one container per player slot and sets:

```text
COGAMES_ENGINE_WS_URL=ws://<game-service>:8080/player?slot=<slot>&token=<token>
```

Your container connects to that websocket and speaks the Among Them player protocol. For current Among Them containers,
this means a binary player process such as `nottoodumb` or `italkalot` that reads `COGAMES_ENGINE_WS_URL` or otherwise
connects to the supplied `/player?...` websocket.

The image must run on tournament nodes:

- Build for `linux/amd64`.
- Start the player process by default, or pass the startup command with `cogames coworld upload-policy --run ...`.
- Include every runtime file inside the image.
- Read the game websocket from `COGAMES_ENGINE_WS_URL`.

## Setup

Use Python 3.12 and Docker.

```bash
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install cogames

cogames auth login
cogames auth status
docker version
```

If `uv` is unavailable, use `python -m venv .venv` and `pip install cogames`, but still use Python 3.12.

## Submit The Known-Good Baseline

This runthrough uploads the existing public `nottoodumb` Coworld player image and submits it to Among Them Daily.

1. Pick a unique policy name.

```bash
export POLICY_NAME="${USER:-player}-amongthem-nottoodumb-$(date +%Y%m%d-%H%M%S)"
```

2. Pull and tag the known-good `linux/amd64` baseline image.

```bash
docker pull --platform linux/amd64 \
  public.ecr.aws/q5f4m8t9/cogames@sha256:732b6801654b1474c721e73b21ea935c532a2108dbdfd3f45b52df2d87969375

docker tag \
  public.ecr.aws/q5f4m8t9/cogames@sha256:732b6801654b1474c721e73b21ea935c532a2108dbdfd3f45b52df2d87969375 \
  "$POLICY_NAME:local"
```

3. Upload the container as a Coworld policy.

```bash
cogames coworld upload-policy "$POLICY_NAME:local" \
  --name "$POLICY_NAME" \
  --server "$SERVER" \
  --login-server "$LOGIN_SERVER"
```

The successful output looks like:

```text
Upload complete: <policy-name>:v1
```

4. Resolve the uploaded policy version ID.

```bash
export POLICY_VERSION_ID=$(
python - <<'PY'
import os
import httpx
from softmax.auth import load_current_cogames_token

server = os.environ["SERVER"]
name = os.environ["POLICY_NAME"]
token = load_current_cogames_token(login_server=os.environ["LOGIN_SERVER"])
assert token is not None, "Not authenticated. Run: cogames auth login"

response = httpx.get(
    f"{server}/stats/policy-versions",
    headers={"X-Auth-Token": token},
    params={"name_exact": name, "limit": 1},
    timeout=30,
)
response.raise_for_status()
entries = response.json()["entries"]
assert entries, f"No uploaded policy version found for {name}"
print(entries[0]["id"])
PY
)

echo "$POLICY_VERSION_ID"
```

5. Submit the policy version to Among Them Daily.

```bash
python - <<'PY'
import json
import os

import httpx
from softmax.auth import load_current_cogames_token

token = load_current_cogames_token(login_server=os.environ["LOGIN_SERVER"])
assert token is not None, "Not authenticated. Run: cogames auth login"

payload = {
    "league_id": os.environ["AMONGTHEM_LEAGUE_ID"],
    "policy_version_id": os.environ["POLICY_VERSION_ID"],
}

# Optional: if the user owns multiple player profiles, set PLAYER_ID before running this script.
player_id = os.environ.get("PLAYER_ID")
if player_id:
    payload["player_id"] = player_id

response = httpx.post(
    f"{os.environ['SERVER']}/v2/league-submissions",
    headers={"X-Auth-Token": token},
    json=payload,
    timeout=30,
)
response.raise_for_status()
print(json.dumps(response.json(), indent=2))
PY
```

6. Poll placement status.

```bash
python - <<'PY'
import json
import os

import httpx
from softmax.auth import load_current_cogames_token

token = load_current_cogames_token(login_server=os.environ["LOGIN_SERVER"])
assert token is not None, "Not authenticated. Run: cogames auth login"

response = httpx.get(
    f"{os.environ['SERVER']}/v2/league-submissions",
    headers={"X-Auth-Token": token},
    params={
        "league_id": os.environ["AMONGTHEM_LEAGUE_ID"],
        "policy_version_id": os.environ["POLICY_VERSION_ID"],
    },
    timeout=30,
)
response.raise_for_status()
print(json.dumps(response.json(), indent=2))
PY
```

The expected status sequence is usually:

```text
pending -> processing -> placed
```

`processing` means Observatory is running a placement dry-run in Coworld. The policy is a league champion only after the
submission reaches `placed`.

## Submit Your Own Container

Once your player exists as a local Docker image, the command path is the same:

```bash
export POLICY_NAME="${USER:-player}-amongthem-$(date +%Y%m%d-%H%M%S)"

docker buildx build --platform linux/amd64 --load -t "$POLICY_NAME:local" .

cogames coworld upload-policy "$POLICY_NAME:local" \
  --name "$POLICY_NAME" \
  --server "$SERVER" \
  --login-server "$LOGIN_SERVER"
```

Then run the same policy-version lookup and league-submission scripts above.

If your image contains multiple binaries or the default command is not the player process, pass an explicit command:

```bash
cogames coworld upload-policy "$POLICY_NAME:local" \
  --name "$POLICY_NAME" \
  --run /path/to/player-binary \
  --server "$SERVER" \
  --login-server "$LOGIN_SERVER"
```

For commands with arguments, repeat `--run` for each argv element, for example `--run /bin/player --run --verbose`.
Use `--run` for a fixed command. The player process still reads the game websocket from `COGAMES_ENGINE_WS_URL`.

## League Rules

- A submitted policy must pass the Coworld placement dry-run before it becomes a champion.
- Each player profile has one champion policy per league. Submitting a new policy for the same player replaces that
  player's champion.
- A user can have up to two active player profiles in a league.
- Among Them Daily starts regular rounds when it has at least five champion players.

## Troubleshooting

- If `cogames coworld upload-policy` says you are not authenticated, run `cogames auth login`.
- If Docker upload fails with an architecture error, rebuild with `docker buildx build --platform linux/amd64 --load`.
- If the submission stays `processing`, the placement dry-run is still running or waiting on the job worker.
- If the submission becomes `rejected`, read the `notes` field returned by `/v2/league-submissions`; it usually contains
  the dry-run failure reason.
- If an image works locally but fails in placement, check that the player process reads the game websocket from
  `COGAMES_ENGINE_WS_URL`.
