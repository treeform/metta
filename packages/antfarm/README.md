Antfarm is an actor orchestration layer

(We call the actors "ants" to disambiguate from the use of "actor" in RL's actor/critic model.)

## Status

For now, the focus is on running episodes, and the players that participate in them. This is going to involve native binaries, claude code and other things that run on VMs, and other parts that run as JS workers

Cloudflare's offering is surprisingly mature, including:

- LLM integration
- An actor model
- The ability to manage VMs ("instances")

Given this, and that we need to run a lot of jobs that don't fit as pure JS ants, we're looking at Cloudfare first

Antfarm hosts CoGame containers — see `packages/coworld/src/coworld/COGAME_README.md` for the contract. Each game container reads `COGAME_CONFIG_URI`, listens on `:8080`, and POSTs results / replay back to the runner. Each player container reads `COGAMES_ENGINE_WS_URL` and connects to the game's `/player` websocket.

## Running

Build the game image (paintarena example) locally, then deploy:

```sh
docker build --platform=linux/amd64 -t coworld-paintarena:latest \
  packages/coworld/src/coworld/examples/paintarena
bazel run //packages/antfarm:deploy-logs   # one-time, provisions R2 + Logpush
bazel run //packages/antfarm:deploy        # main app (workers + containers)
```

Start a game:

```sh
curl -X POST https://antfarm-episode.malcolm-handley.workers.dev/games \
  -H "Content-Type: application/json" \
  -d '{
    "game": {
      "url": "https://paintarena-game.malcolm-handley.workers.dev",
      "config": {
        "width": 12, "height": 8, "max_ticks": 100, "tick_rate": 5,
        "player_connect_timeout_seconds": 180,
        "players": [{"name": "Sweep 1"}, {"name": "Sweep 2"}]
      }
    },
    "players": [
      {"url": "https://paintarena-sweep.malcolm-handley.workers.dev"},
      {"url": "https://paintarena-sweep.malcolm-handley.workers.dev"}
    ]
  }' | jq
```

The episode worker generates a token per slot, injects `tokens[]` into the game config, POSTs it to the game, then POSTs each player's `COGAMES_ENGINE_WS_URL` to its player worker. Returns `{game: {gameId, gameUrl, gameGlobalUrl}, players}`. Open `${gameGlobalUrl}` (replace `wss`/`https` accordingly) or `${gameUrl}/clients/global` to watch.
