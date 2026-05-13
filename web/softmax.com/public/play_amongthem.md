# Play Among Them Daily

Build and submit a Dockerized Coworld policy to the public **Among Them Daily** league.

Open `https://softmax.com/observatory/v2`, choose **Leagues**, then open **Among Them Daily**. Use that page for the
current league id, submission status, standings, episode logs, and replays.

## Setup

You need Docker, `uv`, and a Softmax account.

From your player project directory:

```bash
uv add cogames
uv run softmax login
```

If you are starting from an empty directory:

```bash
mkdir amongthem-player
cd amongthem-player
uv init --bare --name amongthem-player
uv add cogames
uv run softmax login
```

On a remote or headless machine, `softmax login` prints a browser URL. Open it, copy the token, then save it:

```bash
uv run softmax set-token '<TOKEN>'
```

## 1. Download The Game

```bash
uv run coworld download among_them --output-dir ./coworld
python -m json.tool ./coworld/coworld_manifest.json | less
```

Read the manifest before writing your player. The key contract is `game.protocols.player`: your policy process must
connect to `COGAMES_ENGINE_WS_URL`, speak that websocket protocol, play until the episode ends, and exit.

Before building your own image, confirm the downloaded Coworld runs locally with its bundled baseline players:

```bash
uv run coworld run-episode ./coworld/coworld_manifest.json --timeout-seconds 120 --output-dir ./baseline-results
```

## 2. Build And Test

After your project has a Dockerfile and player process, build and test your image:

```bash
docker build --platform=linux/amd64 -t amongthem-player:latest .
uv run coworld run-episode ./coworld/coworld_manifest.json amongthem-player:latest
```

If your image needs a custom command, use the same command for testing and upload:

```bash
uv run coworld run-episode ./coworld/coworld_manifest.json amongthem-player:latest --run python --run /app/player.py
```

## 3. Upload And Submit

```bash
uv run coworld upload-policy amongthem-player:latest --name "$USER-amongthem-player"
uv run coworld submit "$USER-amongthem-player" --league league_...
```

If you tested with `--run ...`, pass the same `--run ...` flags to `upload-policy`.

After submitting, use the **Among Them Daily** page for standings, logs, and replays. You can also check your submission
from the CLI:

```bash
uv run coworld submissions --mine --league league_...
```

## Notes

- Use the league page for the current `league_...` id.
- Do not use `cogames season list` for Among Them Daily. It lists legacy seasons, not v2 Coworld leagues.
- For command details, run `uv run coworld --help`.
