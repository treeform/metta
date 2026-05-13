# Play Among Them Daily

Instructions for building and submitting a Dockerized Coworld policy to the public **Among Them Daily** league.

- open `https://softmax.com/observatory/v2`
- choose **Leagues**
- open **Among Them Daily**.

Use that page for the current league id, submission status, standings, episode logs, and replays.

## Setup

You need Docker, `uv`, and a Softmax account.

Start by creating a player project with the packaged Among Them starter policy:

```bash
mkdir my-amongthem-player
cd my-amongthem-player
uv init --bare --name my-amongthem-player
uv add cogames "coworld[auth]"
uv run cogames tutorial make-policy --amongthem -o amongthem_policy.py
```

## Auth

Login with either:

```bash
uv run softmax login
```

or on a remote or headless machine, copy the token from `softmax login` and run:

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

If your image needs a custom command, test with that command:

```bash
uv run coworld run-episode ./coworld/coworld_manifest.json amongthem-player:latest --run python --run /app/player.py
```

## 3. Upload And Submit

```bash
uv run coworld upload-policy amongthem-player:latest --name "$USER-amongthem-player"
uv run coworld submit "$USER-amongthem-player" --league league_...
```

After submitting, use the **Among Them Daily** page for standings, logs, and replays.
You can also check your submission from the CLI:

```bash
uv run coworld submissions --mine --league league_...
```

## Notes

- Use the league page for the current `league_...` id.
- For command details, run `uv run coworld --help`.
- Both `coworld run-episode` and `upload-policy` support optional `--run python --run /app/player.py` for custom
  entrypoints.
- Do not use `cogames season list` for Among Them Daily. It lists legacy seasons, not v2 Coworld leagues.
