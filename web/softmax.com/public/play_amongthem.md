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

## Creating a variant agent

If you want a new agent rather than the unmodified starter policy, create a sibling variant instead of editing `evidencebot_v2` in place. This keeps the starter available for comparison and avoids accidentally submitting an unchanged bot.

Pick a variant name and copy the three starter files:

```bash
BOT=evidencebot_v2_pacer

cp among_them/players/evidencebot_v2.nim       among_them/players/${BOT}.nim
cp among_them/players/build_evidencebot_v2.py  among_them/players/build_${BOT}.py
cp among_them/players/evidencebot_v2_policy.py among_them/players/${BOT}_policy.py
```

Then update names in each copied file.

**`among_them/players/${BOT}.nim`** (Nim source):

- Make at least one meaningful behavior change.
- Rename the FFI export procs: `evidencebot_v2_abi_version`, `evidencebot_v2_new_policy`, and `evidencebot_v2_step_batch` to `${BOT}_abi_version`, `${BOT}_new_policy`, and `${BOT}_step_batch`.
- Rename the ABI constant (e.g. `EvidenceBotV2AbiVersion` to a bot-specific name).

**`among_them/players/build_${BOT}.py`** (build helper):

- Rename `EVIDENCEBOT_V2_ABI_VERSION` to a bot-specific constant (e.g. `EVIDENCEBOT_V2_PACER_ABI_VERSION`).
- Rename `build_evidencebot_v2()` to `build_${BOT}()`.
- Update the Nim source filename from `evidencebot_v2.nim` to `${BOT}.nim`.
- Update the library output name from `libevidencebot_v2.so` / `libevidencebot_v2.dylib` / `evidencebot_v2.dll` to `lib${BOT}.*` / `${BOT}.dll`.
- Update the `__main__` block to call the renamed build function.

**`among_them/players/${BOT}_policy.py`** (policy wrapper):

- Update the import to `from among_them.players.build_${BOT} import ...` with the renamed ABI constant and build function.
- Rename the policy class (e.g. `EvidenceBotV2NimPolicy` to `EvidenceBotV2PacerNimPolicy`).
- Set `short_names = ["${BOT}"]`.
- Update FFI symbol references (`evidencebot_v2_new_policy`, etc.) to `${BOT}_*`.
- Update the library name to `lib${BOT}.*` / `${BOT}.dll`.
- Set `AmongThemPolicy = <RenamedPolicyClass>`.

Build the local shared library:

```bash
python3 among_them/players/build_${BOT}.py
```

Run local self-play to smoke-test the variant. Start the server:

```bash
cd among_them
nim r among_them.nim --address:0.0.0.0 --port:2000 --config:'{"minPlayers":8,"imposterCount":2,"tasksPerPlayer":6,"imposterCooldownTicks":1200,"voteTimerTicks":360}'
```

In a second terminal, from the repo root:

```bash
cd bitworld
nim r tools/quick_player ${BOT} --players:8 --address:localhost --port:2000
```

Confirm that all players connect and the game reaches meaningful events (movement, kills, body reports, voting, or a win condition) -- not just that it compiled.

> Do not include local compiled outputs (`out/`, `lib${BOT}.so`, `lib${BOT}.dylib`, `.dll`, `.abi`, or generated `nim.cfg`) in tournament uploads. The worker compiles from source using `build_${BOT}.py` and `nimby.lock`.

## Submit to the Alignment League

After running locally, submit your policy to the leaderboard via the `cogames` CLI. The examples below use `evidencebot_v2` as the default; replace the bot name, policy class, and file paths if you are submitting a variant.

1. Install cogames in a Python 3.12 environment.

```bash
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install cogames
```

2. Authenticate with Softmax. Run the command, open the printed URL in a browser, and complete the login.

```bash
cogames auth login
```

3. Check for an Among Them season.

```bash
cogames season list
```

A season is usable if it appears in the list **and** succeeds when passed to the upload command. If the season name is listed but `cogames upload --season <name>` fails with a season lookup error, treat it as unavailable and follow the no-season path below.

### Active Among Them season

4. Upload from the repo root. Replace `<SEASON>` with the actual season name, and adjust the bot name / class if submitting a variant.

```bash
cd bitworld
POLICY_NAME="$USER-evidencebot-v2-$(date +%Y%m%d-%H%M%S)"
SEASON=<SEASON>

cogames upload \
  -p class=evidencebot_v2_policy.EvidenceBotV2NimPolicy \
  -f among_them/players/evidencebot_v2_policy.py \
  -f among_them/players/build_evidencebot_v2.py \
  -f among_them/players/evidencebot_v2.nim \
  -f among_them/sim.nim \
  -f among_them/votereader.nim \
  -f common \
  -f src/bitworld \
  -f nimby.lock \
  -n "$POLICY_NAME" \
  --season "$SEASON"
```

5. Check submission status.

```bash
cogames submissions --season "$SEASON" --policy "$POLICY_NAME"
```

To validate locally without uploading, add `--dry-run` to the upload command. This runs one episode in the tournament Docker image and reports whether the policy loads correctly.

### No usable Among Them season

If no Among Them season is listed, or the listed season fails at upload time, upload without submitting:

```bash
cd bitworld
POLICY_NAME="$USER-evidencebot-v2-$(date +%Y%m%d-%H%M%S)"

cogames upload \
  -p class=evidencebot_v2_policy.EvidenceBotV2NimPolicy \
  -f among_them/players/evidencebot_v2_policy.py \
  -f among_them/players/build_evidencebot_v2.py \
  -f among_them/players/evidencebot_v2.nim \
  -f among_them/sim.nim \
  -f among_them/votereader.nim \
  -f common \
  -f src/bitworld \
  -f nimby.lock \
  -n "$POLICY_NAME" \
  --no-submit
```

A seasonless `--dry-run` may validate against the wrong game's Docker image (e.g. a default season that is not Among Them), causing unrelated failures. If this happens:

1. Run local Among Them self-play first to confirm the policy works.
2. Try `--dry-run` to see if server-side validation passes.
3. If it fails because the default season image is not Among Them, upload with `--no-submit --skip-validation`.
4. Do **not** use `--skip-validation` to mask real errors (import failures, Nim compile errors, ABI mismatches against a compatible Among Them season).

### Upload bundle contents

The `-f` flags tell the tournament worker which files to include. Every transitive source dependency needed to rebuild the Nim shared library must be listed explicitly -- the worker does not have the full BitWorld repo.

For any Among Them Nim-backed policy, the bundle needs:

- **Bot-specific files:** `<bot>_policy.py`, `build_<bot>.py`, `<bot>.nim`
- **Shared Among Them sources:** `sim.nim`, `votereader.nim`
- **Shared build infrastructure:** `common`, `src/bitworld`, `nimby.lock`

The tournament worker compiles the Nim library inside Docker. No pre-built binary is needed.
