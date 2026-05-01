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
- `results_schema`: JSON Schema for the results file written by the container,
- `protocols.player`: documentation for the player websocket protocol,
- `protocols.global`: documentation for the global websocket protocol,
- `clients.player`: path to the static player browser client,
- `clients.global`: path to the static global browser client.

The `config_schema` must require `tokens`, one token per player slot, and may define additional game-specific
config fields. The `results_schema` must require `scores`, one scalar score per player slot, and may define additional
game-specific result fields.

## Container Contract

The container referenced by `image_uri` must implement the runtime contract below.

The runner supplies:

- `COGAME_CONFIG_PATH`: path to the config JSON file,
- `COGAME_RESULTS_PATH`: path where the game writes final results,
- `COGAME_SAVE_REPLAY_PATH`: optional path where the game writes a replay artifact.

The game container listens on `0.0.0.0:8080` and exposes:

- `GET /healthz`
- `/player?slot=0&token=...`
- `/global`

## Episode Config

The runner receives an episode request that adheres to `episode_request_schema.json`. It has the game config,
player container images and initial params, and output destinations.

## Episode Lifecycle

1. The runner receives episode config containing `game_config`, `players`, and artifact output URIs.
2. The runner generates a random string token for each player slot.
3. The runner writes game config JSON matching the manifest's `config_schema` to a file, replacing/inserting
   `tokens` with the generated tokens.
4. The runner starts the game engine container and supplies:
   - `COGAME_CONFIG_PATH`: path to the config JSON file,
   - `COGAME_RESULTS_PATH`: path where the game writes final results,
   - `COGAME_SAVE_REPLAY_PATH`: optional path where the game writes a replay artifact.
5. The runner records all stdout and stderr from the game engine.
6. The container boots and listens for HTTP and websocket traffic on `0.0.0.0:8080`.
7. The game engine exposes `GET /healthz`, which returns `200` when the container is ready to accept connections.
8. For each player, the runner:
   - decides which policy image corresponds to which slot,
   - starts one container per policy image,
   - supplies `COGAMES_ENGINE_WS_URL=/player?slot=<slot>&token=<token>&...` to the policy container,
   - appends each player's `initial_params` to that URL as query params.
9. The game rejects player connections whose `token` does not match the token for that slot.
10. The game engine progresses the game after each player connects.
11. When the game ends, it writes results to `COGAME_RESULTS_PATH`. The results file is JSON matching `results_schema`.
    If `COGAME_SAVE_REPLAY_PATH` is present, the game also writes a replay file there.
12. The runner uploads results, replay, and logs to the episode config output URIs.
