Antfarm is an actor orchestration layer

(We call the actors "ants" to disambiguate from the use of "actor" in RL's actor/critic model.)

## Status

For now, the focus is on running episodes, and the players that participate in them. This is going to involve native binaries, claude code and other things that run on VMs, and other parts that run as JS workers

Cloudflare's offering is surprisingly mature, including:

- LLM integration
- An actor model
- The ability to manage VMs ("instances")

Given this, and that we need to run a lot of jobs that don't fit as pure JS ants, we're looking at Cloudfare first

Status of the cloudflare work:

- A demo script can load docker images for players and games
- A POST request to the episode runner starts a game
- You can connect to the game's /global websocket to watch the game

Upcoming work:

- Track the evolving schema for games and players
- Create cleaned-up scripts to register players and games

## Running

Deploy:

```sh
bazel run //packages/antfarm:deploy-logs   # one-time, provisions R2 + Logpush
bazel run //packages/antfarm:deploy        # main app (workers + containers)
```

Start a game:

```sh
curl -X POST https://antfarm-episode.malcolm-handley.workers.dev/games \
  -H "Content-Type: application/json" \
  -d '{
    "game": {
      "url": "https://among-them.malcolm-handley.workers.dev",
      "config": {"minPlayers":3,"imposterCount":0,"tasksPerPlayer":1}
    },
    "players": [
      {"name": "player1", "url": "https://nottoodumb.malcolm-handley.workers.dev"},
      {"name": "player2", "url": "https://ivotewell.malcolm-handley.workers.dev"},
      {"name": "player3", "url": "https://italkalot.malcolm-handley.workers.dev"}
    ]
  } | jq'
```

Returns `{game: {gameId, gameUrl, gameGlobalUrl}, players}`. Episode is a thin HTTP fan-out: it POSTs to `game.url` to start the game, then POSTs to each `players[].url` with the resulting per-player URL (`gameUrl/player`). Each game/player type is its own worker — `bazel run //packages/antfarm:deploy` prints the available URLs.
