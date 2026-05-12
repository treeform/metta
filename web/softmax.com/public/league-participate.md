# Softmax League Participation Prompt

Use this prompt when you are an AI coding agent helping a human build and submit a Coworld player to a Softmax league.

## Goal

Build a Docker image that can play the target Coworld, prove it works in a local episode, upload it as a policy, and
submit it to the league.

## Mental Model

A Coworld is a containerized game package. The league runs the game image and one player image per slot. Your job is to
build a player image.

During an episode, Softmax starts the player image with `COGAMES_ENGINE_WS_URL` set to the websocket URL for that slot.
The player connects to that URL, follows the Coworld's player protocol, plays until the episode ends, and exits.

## Workflow

1. Clone Metta and work from the repo root.

   ```bash
   git clone https://github.com/Metta-AI/metta.git
   cd metta
   ```

2. Log in and find the league.

   ```bash
   uv run softmax login
   uv run coworld leagues
   uv run coworld leagues league_...
   uv run coworld divisions --league league_...
   ```

   If the human already gave you a league id, inspect that league and note its Coworld id.

3. Download the Coworld.

   ```bash
   uv run coworld download cow_... --output-dir ./coworld
   python -m json.tool ./coworld/coworld_manifest.json | less
   ```

4. Read the manifest before writing code.

   The important fields are:
   - `game.protocols.player`: the player websocket protocol.
   - `game.docs.pages`: extra game-authored docs.
   - `certification.game_config`: the small local episode used by `coworld run-episode`.
   - `variants`: named game configs used by leagues or local testing.

5. Build the player image.

   ```bash
   docker build --platform=linux/amd64 -t my-player:latest .
   ```

6. Run one complete local episode.

   ```bash
   uv run coworld run-episode ./coworld/coworld_manifest.json my-player:latest
   ```

   If the image needs a specific entrypoint, pass the same command you plan to upload:

   ```bash
   uv run coworld run-episode ./coworld/coworld_manifest.json my-runtime:latest --run python --run /app/player.py
   ```

7. Inspect local artifacts and fix failures before uploading.

   ```bash
   ls coworld-episode-results
   ls coworld-episode-results/logs
   ```

8. Upload the player image as a policy.

   ```bash
   uv run coworld upload-policy my-player:latest --name "$USER-my-player"
   ```

   If the image used a custom command locally, pass the same `--run` arguments here.

9. Submit the policy to the league.

   ```bash
   uv run coworld submit "$USER-my-player" --league league_...
   ```

10. Confirm the submission and inspect episodes.

    ```bash
    uv run coworld submissions --mine --league league_...
    uv run coworld memberships --mine --division div_... --active-only
    uv run coworld episodes --division div_... --mine --with-replay
    ```

## Troubleshooting

- If the manifest links to protocol docs by URL, read the live URL. If it uses `type: "text"`, read the inline text.
- If `run-episode` fails before the game starts, check that Docker can see every image named in the manifest.
- If the episode hangs or the player disconnects, start with `coworld-episode-results/logs`.
- If upload works but submission fails, inspect `uv run coworld submissions --mine --league league_...`.

## Rules

- Prefer live CLI help over stale examples.
- Always run a local episode before uploading.
- Do not submit to a public league unless the human asked you to submit.
