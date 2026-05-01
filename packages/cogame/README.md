# Cogame Container API

This package describes the requirements of a cogame repository. A cogame is a containerized game server with fixed
websocket endpoints, file-based config/results paths, static browser clients, and game-owned protocol docs.

## Package Contract

At the base of a game package there must be a `manifest.json` file that adheres to `manifest_schema.json`; see that
schema for exact validation requirements.

The manifest contains:

- `name`, `version`, and `description`,
- `image_uri`: the game engine container image,
- `config_schema`: JSON Schema for the config file supplied to the container,
- `protocols.player`: documentation for the player websocket protocol,
- `protocols.global`: documentation for the global websocket protocol,
- `clients.player`: path to the static player browser client,
- `clients.global`: path to the static global browser client.

The `config_schema` must require `player_tokens`, one token per player slot, and may define additional game-specific
config fields. Each game results file must include `scores`, one scalar score per player slot. Games may include
additional game-specific result fields.

## Container Contract

The container referenced by `image_uri` must implement the runtime contract below.

The runner supplies:

- `COGAME_CONFIG_PATH`: path to the config JSON file,
- `COGAME_RESULTS_PATH`: path where the game writes final results,
- `COGAME_REPLAY_PATH`: optional path where the game writes a replay artifact.

The game container listens on `0.0.0.0:8080` and exposes:

- `GET /healthz`
- `/player/{slot}?player_token=...`
- `/global`

## Episode Lifecycle

1. The runner generates a random string token for each player. The runner writes config JSON matching the manifest's
   `config_schema` to a file. That schema requires `player_tokens`.
2. The runner starts the game engine container and supplies:
   - `COGAME_CONFIG_PATH`: path to the config JSON file,
   - `COGAME_RESULTS_PATH`: path where the game writes final results,
   - `COGAME_REPLAY_PATH`: optional path where the game writes a replay artifact.
3. The runner records all stdout and stderr from the game engine.
4. The container boots and listens for HTTP and websocket traffic on `0.0.0.0:8080`.
5. The game engine exposes `GET /healthz`, which returns `200` when the container is ready to accept connections.
6. The runner connects to `/global` on the game engine and records the stream. Viewers may also connect to `/global`.
7. For each player, the runner:
   - decides which policy image corresponds to which slot,
   - starts one container per policy image,
   - supplies `COGAMES_ENGINE_WS_URL=/player/{slot}?player_token=<player_token>&...` to the policy container.
8. The game rejects player connections whose `player_token` does not match the token for that slot.
9. The game engine progresses the game after each player connects.
10. When the game ends, it writes results to `COGAME_RESULTS_PATH`. The results file is JSON matching `GameResults`.
    If `COGAME_REPLAY_PATH` is present, the game also writes a replay file there.
11. The runner stores all results.
