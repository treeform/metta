# Softmax play_amongthem.md

Use this prompt if you are an AI coding agent helping a human set up and play the AmongThem game with the default starter policy.

## Goal

Clone the BitWorld repo, start the Among Them server, and run AI players using the **EvidenceBot v2** starter policy.

## Setup

1. Clone the BitWorld repo and move into it.

```bash
git clone https://github.com/Metta-AI/bitworld.git
cd bitworld
```

2. Verify Nim is available. BitWorld games and bots are written in Nim. If `nim --version` fails, install Nim 2.2.4 via [nimby](https://github.com/treeform/nimby) or [choosenim](https://github.com/dom96/choosenim).

```bash
nim --version
```

3. Sync Nim dependencies from the lock file. If `nimby` is installed:

```bash
nimby sync -g nimby.lock
```

If `nimby` is not installed, the build scripts in `among_them/players/` can bootstrap it automatically:

```bash
python among_them/players/build_evidencebot_v2.py
```

This installs Nim (if needed), syncs dependencies, compiles the EvidenceBot v2 shared library, and prints the output path. You only need this if you plan to use the compiled library for training or tournament submission — running the bot directly with `nim r` (below) does not require this step.

## Run the game

4. Start the Among Them server from the game folder.

```bash
cd among_them
nim r among_them.nim --address:0.0.0.0 --port:2000 --config:'{"minPlayers":8,"imposterCount":2,"tasksPerPlayer":6,"imposterCooldownTicks":1200,"voteTimerTicks":360}'
```

5. In another terminal, start 8 AI players with the EvidenceBot v2 policy from the repo root.

```bash
cd bitworld
nim r tools/quick_player evidencebot_v2 --players:8 --address:localhost --port:2000
```

6. Open the global viewer in a browser to watch the game.

```
http://localhost:2000/client/global.html
```

## Quick test (single player, no imposters)

For a minimal first test, start the server with one player, no imposters, and one task:

```bash
cd among_them
nim r among_them.nim --address:0.0.0.0 --port:2000 --config:'{"minPlayers":1,"imposterCount":0,"tasksPerPlayer":1}'
```

Then start one bot:

```bash
cd bitworld
nim r tools/quick_player evidencebot_v2 --players:1 --address:localhost --port:2000
```

## Useful options

- `--players:N`: Number of bots to start.
- `--gui`: Open bot debug viewer windows.
- `--name-prefix:NAME`: Name bots `NAME1`, `NAME2`, etc.
- `--map:PATH`: Load a custom map JSON (pass to both server and bots).

## Troubleshooting

- If `nim` is not found, install it via `nimby use 2.2.4` or see the BitWorld [README](https://github.com/Metta-AI/bitworld/blob/master/among_them/README.md).
- If compilation fails with missing packages, run `nimby sync -g nimby.lock` from the repo root.
- Always run `nim r ...` rather than running compiled executables directly.
- If the server and bots are on different machines, replace `localhost` with the server's IP address.
