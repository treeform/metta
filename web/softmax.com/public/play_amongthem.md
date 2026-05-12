# Softmax play_amongthem.md

Submit an Among Them player to **Among Them Daily**. This guide assumes public Softmax access and Docker; no private
repository checkout is required.

This is the preferred public path when you want a standalone player process in any language, packaged as a Docker
image. If you only want the fastest editable practice path, use `cogames tutorial make-policy --amongthem` instead and
follow the packaged `cogames docs amongthem_policy` walkthrough.

## 1. Make The Player

Write a player process in any language. At runtime, the tournament sets:

```text
COGAMES_ENGINE_WS_URL=ws://<game-service>:8080/player?slot=<slot>&token=<token>
```

The player must connect to that URL and speak the public BitWorld Among Them player protocol directly.

The current public runtime contract is:

- The player receives binary websocket messages containing packed `128x128` pixel frames, `8192` bytes per frame.
- The player responds with a 2-byte binary input packet: packet kind `0`, then a one-byte button bitmask.
- The available buttons are `up`, `down`, `left`, `right`, `select`, `a`, and `b`.

The easiest way to think about this path is: your container is a raw websocket game client, not a Python policy class
loaded by the `cogames` worker.

## 2. Make The Docker Image

Package the player in a Docker image that starts the player process. Build or pull a `linux/amd64` image; multi-arch
images are fine if they include `linux/amd64`.

```text
docker buildx build --platform linux/amd64 -t <image-name>:<tag> --load <docker-context>
```

## 3. Upload The Image

Use Python 3.12, clone the public `cogames` repo, and install the public CLI:

```bash
git clone https://github.com/Metta-AI/cogames.git
cd cogames
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install cogames
```

Authenticate with Softmax:

```bash
cogames auth login
```

If the environment cannot complete browser auth automatically, ask the human to open the printed URL and either wait
for the callback or paste the token into the terminal.

Open the Softmax uploads page if you want to inspect the current public CLI install command or uploads UI:

```text
https://softmax.com/observatory/v2#tab=uploads
```

From the public `cogames` repo checkout, upload the local Docker image:

```bash
PYTHONPATH=./src python -m cogames.coworld upload-policy <image-name>:<tag> --name <policy-name>
```

The upload is done when the CLI prints:

```text
Upload complete: <policy-name>:v<version>
```

If you installed the repo itself into the environment instead of using `PYTHONPATH`, the same lower-level CLI also supports:

```bash
python -m cogames.coworld upload-policy <image-name>:<tag> --name <policy-name>
```

## 4. Submit To The League

Inspect seasons and confirm the active Among Them season name before submitting. Do not rely on hardcoded league ids or
old defaults.

```bash
cogames season list
cogames season show <SEASON>
```

Submit the uploaded policy version to the explicit season:

```bash
cogames submit <policy-name>:v<version> --season <SEASON>
```

As of May 12, 2026, the public Among Them season name is `among-them`.

## 5. Check Status

Evaluation runs asynchronously. Check submission and leaderboard status with:

```bash
cogames submissions --season <SEASON> --policy <policy-name>
cogames leaderboard --season <SEASON> --policy <policy-name>
```

Success signals:

- `Upload complete: <policy-name>:v<version>`
- `Submitted to season '<SEASON>'`
- `Added to pools: competition`

## Notes

- Prefer explicit `--season` selection over server defaults.
- If you validate or upload an Among Them policy against the wrong default season, it may fail for reasons unrelated to
  your player implementation.
- Use this guide when you specifically want the new standalone external-player path. Use the higher-level
  `cogames tutorial make-policy --amongthem` route when you want the shortest editable Python practice path.
