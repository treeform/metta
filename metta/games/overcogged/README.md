# Overcogged

Overcogged is a kitchen coordination game built on MettaGrid.
Tickets arrive over time, your agents prepare dishes at stations, and you score by serving correct dishes before tickets expire.

The packaged `cogames.games.overcogged` surface now contains two missions:
- `basic`: the kitchen coordination mission documented in this README and used by the Metta recipe surface.
- `classic`: the original cog-assembly Overcogged mission preserved in [classic/rules.md](/Users/relh/Code/fifthspace/metta/packages/cogames/src/cogames/games/overcogged/classic/rules.md).

This README is intentionally plain English and operational. It explains:
- how to run the game,
- what the gameplay loop is,
- what every station does,
- how scoring works,
- how to test the game without GUI,
- how to run release checks,
- how to regenerate art and map assets.

## 1) If You Only Run One Command

Run one short headless episode (fast sanity check):

```bash
metta play overcogged cogs=1 max_steps=40 policy_uri=metta://policy/overcogged_agent render=none autostart=true seed=7
```

What success looks like:
- command exits with code 0,
- terminal prints `Episode Complete!`,
- you see final reward summary.

## 2) Quick Start (GUI And Non-GUI)

Headless (no window, best for testing loop):

```bash
metta play overcogged cogs=1 max_steps=120 policy_uri=metta://policy/overcogged_agent render=none autostart=true seed=7
```

GUI (watch the kitchen in MettaScope):

```bash
metta play overcogged cogs=1 max_steps=120 policy_uri=metta://policy/overcogged_agent render=gui autostart=true seed=7
```

Repo default shortcut:

```bash
metta play overcogged
```

`metta play overcogged` uses recipe defaults. For deterministic debugging, prefer explicit values for `cogs`, `max_steps`, and `seed` as shown above.
The default shortcut currently launches 4 scripted agents on the compact friendly kitchen layout so the scene reads clearly in MettaScope instead of opening in an 8-agent pileup.

## 3) Default Kitchen Layout

The default map is intentionally shaped like an early Overcogged kitchen:
- ingredient pickup, prep, and hot stations run across the top edge,
- plates, serving, and washing live on the right/bottom service side,
- the middle stays open as the main circulation lane,
- perimeter wall tiles render as kitchen counters, not stone walls.

The goal is to match the canonical Overcogged read:
- compact rectangular kitchen,
- counters around the perimeter,
- central movement lane,
- obvious left-to-right recipe flow.

## 4) What "Play" Means In This Repo

In this repo, "play" means policy rollout, not direct keyboard control.

A play run does this:
- creates the Overcogged environment,
- loads a policy (scripted or learned),
- steps the simulation for `max_steps`,
- prints rewards and rollout stats,
- optionally renders GUI.

If you want to test mechanics, use headless commands and audits.

## 5) Core Objective

The objective is simple:
- serve valid orders quickly,
- keep queue depth under control,
- avoid burns,
- avoid ticket expiries,
- keep plate cycle healthy (clean -> dirty -> wash -> clean).

Episodes end at `max_steps`. There is no manual "win screen"; quality is judged by served/expired balance, throughput, and star/medal outputs.

## 6) Event System And Queue Model

Overcogged uses an event-driven ticket loop:
- new tickets arrive over time,
- each ticket has a lifetime and can expire,
- queue depth grows when service is too slow,
- serving removes a matching active ticket,
- queue metrics are logged in audits.

This is the main pressure mechanism. If your policy falls behind, queue depth and expiries rise.
Default order mix is soup-first, but not soup-only, so the launch game opens like classic Overcogged without collapsing into a single slow recipe.

## 7) Items, States, And Stations

### Ingredients and dish-related states

- raw ingredients: vegetable, meat
- prep states: active chop progress -> chopped ingredient
- cooking states: soup `cooking -> ready -> burned`
- fryer states: fries `frying -> ready -> burned`
- plate states: `clean_plate -> dirty_plate -> clean_plate` (via wash)

### Station reference

- `veg_station`: gives raw vegetables.
- `meat_station`: gives raw meat.
- `chopping_station`: active multi-step chopping loop for veg/meat, then plates salad.
- `cooking_station`: starts soup, serves ready soup to plate, clears burned soup.
- `fryer_station`: starts fries, serves ready fries to plate, clears burned fries.
- `plate_station`: provides clean plates.
- `serving_station`: submits finished plated dish to active matching ticket.
- `wash_station`: active multi-step washing loop for dirty -> clean plate.
- `order_board`: tracks active orders and queue pressure.

## 8) Recipes In Plain English

### Salad

1. Take veg.
2. Stay on chopping station until chop completes.
3. Plate chopped veg.
4. Serve at serving station.

### Soup

1. Take veg and meat.
2. Stay on chopping station until each chop completes.
3. Start soup at cooking station.
4. Wait for ready state.
5. Plate and serve.
6. If left too long, clear burned soup before continuing.

### Fries

1. Take veg.
2. Stay on chopping station until chop completes.
3. Start fries at fryer station.
4. Wait for ready state.
5. Plate and serve.
6. If left too long, clear burned fries before continuing.

## 9) Scoring And Quality Tiers

Episode reward reflects:
- positive reward for valid serves,
- pressure/penalties from missed service quality (like expiries and low throughput).

Audit output also maps performance to stars and medal:
- `none`: 0 stars
- `bronze`: 1 star
- `silver`: 2 stars (ship baseline)
- `gold`: 3 stars

## 10) Variants (Difficulty, Layout, Mechanics Tree)

Difficulty-style variants:
- `tutorial`: salad-first onboarding with wide deterministic layout and no wash/burn pressure.
- `easy`: slower arrivals, easier pacing.
- `hard`: faster arrivals, tighter timing.
- `rush_hour`: highest pressure profile.

Layout-style variants:
- `tight_hub`: tighter base layout.
- `layout_line`: line-oriented station order.
- `layout_reverse`: reversed line ordering.
- `layout_compact`: compact service-side cluster.
- `layout_tight_flow`: tight flow-focused layout.

Mechanics-tree variants (primarily for curriculum composition):
- `salad_recipe`
- `soup_recipe`
- `fries_recipe`
- `dishwashing`
- `soup_burn`
- `fries_burn`

`full` enables all launch mechanics. `metta play overcogged` defaults to full behavior.

Example:

```bash
metta play overcogged cogs=1 max_steps=300 variants=hard,tight_hub policy_uri=metta://policy/overcogged_agent render=none autostart=true seed=7
```

## 11) Tight Non-GUI Test Loop (Recommended)

Use this loop while developing mechanics or policies.

### A) Quick smoke rollout

```bash
metta play overcogged cogs=1 max_steps=80 policy_uri=metta://policy/overcogged_agent render=none autostart=true seed=7
```

### B) Scripted policy audit

```bash
python -m metta.games.overcogged.audit --episodes 3 --num-agents 1 --max-steps 300 --seed 7
```

Same audit through recipe runner:

```bash
./tools/run.py overcogged.audit episodes=3 num_agents=1 max_steps=300 seed=7
```

### C) Compare against random baseline

```bash
python -m metta.games.overcogged.audit --policy-uri metta://policy/overcogged_agent --baseline-policy-uri metta://policy/random --episodes 3 --num-agents 1 --max-steps 300 --seed 7
```

### D) Enforce quality gates (non-zero exit on failure)

```bash
python -m metta.games.overcogged.audit --episodes 3 --num-agents 1 --max-steps 300 --seed 7 --enforce-gates --gate-profile default
```

### E) Enforce mechanics coverage

```bash
python -m metta.games.overcogged.audit --episodes 3 --num-agents 1 --max-steps 220 --seed 7 --enforce-gates --gate-profile default --enforce-mechanics --mechanics-profile core --min-completion-rate 1.0 --min-mechanics-score 1.0
```

Full mechanics profile (includes fries-path requirements):

```bash
python -m metta.games.overcogged.audit --episodes 3 --num-agents 4 --max-steps 300 --seed 7 --variants hard,tight_hub --enforce-gates --gate-profile hard --enforce-mechanics --mechanics-profile full --min-completion-rate 1.0 --min-mechanics-score 1.0
```

### F) Persist machine-readable audit artifacts

```bash
python -m metta.games.overcogged.audit --episodes 3 --num-agents 1 --max-steps 300 --seed 7 --output-json overcooked_audit.json --episodes-jsonl overcooked_episodes.jsonl
```

## 12) Release And Balance Validation

Release suite check (multi-scenario, multi-seed):

```bash
python -m metta.games.overcogged.audit --release-check --release-suite default --release-seeds 7,11,13 --release-episodes-per-seed 2 --max-steps 300 --num-agents 1 --release-min-pass-rate 1.0 --output-json overcooked_release.json
```

Balance/soak sweep across agent counts:

```bash
python -m metta.games.overcogged.balance_sweep --scenario-suite default --agent-counts 1,2,3,4 --seeds 7,11,13 --episodes-per-seed 2 --max-steps 300 --require-completion --min-pass-rate 1.0 --output-json overcooked_balance_sweep.json
```

Same sweep via recipe runner:

```bash
./tools/run.py overcogged.balance_sweep scenario_suite=default agent_counts=1,2,3,4 seeds=7,11,13 episodes_per_seed=2 max_steps=300 require_completion=true min_pass_rate=1.0 output_json=overcooked_balance_sweep.json
```

Generate threshold recommendations from sweep output:

```bash
python -m metta.games.overcogged.balance_sweep --scenario-suite default --agent-counts 1,2,3,4,8 --seeds 7,11,13,17,19 --episodes-per-seed 2 --max-steps 300 --recommend-thresholds --output-json overcooked_balance_sweep.json
```

If you set `--enforce-gates`, the command fails fast on gate failure.

## 13) Scripted Agent

Default scripted policy:
- URI: `metta://policy/overcogged_agent`
- module: `metta.games.overcogged.agent.overcogged_agent`
- behavior: role-aware split in multi-agent runs (prep, cook, server).

## 14) Training (Smoke And Full)

Short training smoke:

```bash
./tools/run.py recipes.game.overcogged.train run=overcooked_smoke_short trainer.total_timesteps=2048 evaluator.epoch_interval=0 checkpointer.epoch_interval=0
```

Default training now uses a mechanics tree curriculum in `metta/games/overcogged/tree_curriculum.py`.
Tree mechanics:
- `salad_recipe`
- `soup_recipe`
- `fries_recipe`
- `dishwashing`
- `soup_burn`
- `fries_burn`

The tree keeps a stable full-game interface (`variants=full`) while sampling dependency-closed mechanic subsets for training tasks.

To train on a fixed scenario instead of tree sampling, pass explicit variants:

```bash
./tools/run.py recipes.game.overcogged.train variants=hard,layout_compact trainer.total_timesteps=2048 evaluator.epoch_interval=0 checkpointer.epoch_interval=0
```

## 15) Art And Map Pipeline

All Overcogged visual assets live under:
- `packages/mettagrid/nim/mettascope/data/overcogged/`

Important generated outputs:
- `objects/overcooked_*.png`
- `resources/*.png`
- `terrain/stamp.{veg,meat,plate,chopping,cooking,fryer,serving,wash,order_board}.png`
- `terrain/repeating.kitchen_floor.png`
- `minimap/*.png`
- `icons/objects/*.png`

Regenerate deterministic kitchen terrain:

```bash
python scripts/assetgen/build_kitchen_terrain.py --data-dir packages/mettagrid/nim/mettascope/data
```

Generate object/resource art from prompt manifest:

```bash
python scripts/assetgen/generate_assets.py --prompts metta/games/overcogged/assets/prompts/assets.tsv --out-dir packages/mettagrid/nim/mettascope/data
```

Regenerate minimap and object icons:

```bash
python scripts/assetgen/generate_minimap_icons.py
python scripts/assetgen/generate_object_icons.py
```

Rebuild atlases after any art changes:

```bash
cd packages/mettagrid/nim/mettascope
nim r -d:release tools/gen_atlas.nim
```

## 16) Troubleshooting

### Unknown assets or wrong sprites in GUI

1. Regenerate terrain:

```bash
python scripts/assetgen/build_kitchen_terrain.py --data-dir packages/mettagrid/nim/mettascope/data
```

2. Rebuild MettaScope atlas:

```bash
cd packages/mettagrid/nim/mettascope && nim r -d:release tools/gen_atlas.nim
```

3. Run Overcogged asset tests:

```bash
uv run pytest tests/metta/games/overcogged/test_assets.py -q
```

### Play command fails

- prefer explicit command from Quick Start,
- confirm policy URI `metta://policy/overcogged_agent` resolves,
- test headless first with `render=none`,
- if command-line args are unclear, run `metta play overcogged --help`.

## 17) Launch Content Lock And CI

Launch content lock file:
- `metta/games/overcogged/content_lock.py` (`LAUNCH_CONTENT_PROFILE_V1`)

CI gate:
- `.github/workflows/checks.yml` runs `Overcogged Release Gates` and uploads release JSON artifacts.

## 18) Practical Ship Checklist

Before calling the game ship-ready, run this checklist:

1. `metta play overcogged ... render=none` succeeds with deterministic seed.
2. `metta play overcogged ... render=gui` renders correctly (no unknown assets).
3. `python -m metta.games.overcogged.audit --enforce-gates ...` passes.
4. `python -m metta.games.overcogged.audit --enforce-mechanics ...` passes.
5. `python -m metta.games.overcogged.audit --release-check ...` passes.
6. `python -m metta.games.overcogged.balance_sweep ...` meets pass-rate target.
7. Art regeneration and atlas rebuild complete without errors.
