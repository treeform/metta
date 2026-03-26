# Slanky

Goal-tree scripted policy. Each agent evaluates a priority-ordered goal list each tick;
the first unsatisfied goal executes. See the [repo README](../../../../README.md) for game
mechanics, critical design rules, and failed experiments.

**Current**: v109 | **Config**: 3M/3A/2S | **Self-play**: 23.39 avg

## Role Distribution

- **3 Miners**: 10x extraction (cargo 44). Feed team economy.
- **3 Aligners**: Capture neutral junctions. `max_safe_distance=30` prevents death marches.
- **2 Scramblers**: Flip enemy junctions to neutral. Batch 3 hearts per run.

### Sub-Team Tiling (Tournament)

Roles assigned via `priority_positions = [1, 2, 4, 6, 3, 7, 5, 0]`:

| Agents | Composition |
|--------|-------------|
| 2 | miner, aligner |
| 4 | miner, aligner, scrambler, aligner |
| 6 | miner, aligner, aligner, scrambler, aligner, miner |
| 8 | miner, aligner, aligner, scrambler, aligner, miner, scrambler, miner |

## Goal Chains

### Miner
1. **SurviveGoal** (hp=25)
2. **EmergencyMineGoal** — all-hands when any resource critically low
3. **GetMinerGearGoal** — cargo 4→44
4. **ExploreHubGoal** → **PickResourceGoal** → **DepositCargoGoal** → **MineResourceGoal**
5. **ExploreGoal** — fallback

### Aligner
1. **SurviveGoal** (hp=40, max_safe_distance=30)
2. **GetAlignerGearGoal** — immediate (uses starting resources)
3. **GetHeartsGoal** (min=5, early_free_until=100) — grabs hub's 5 free hearts early
4. **AlignJunctionGoal** — frontier-aware scoring (see below)
5. **ExploreHubGoal** → **PickResourceGoal** → **DepositCargoGoal** → **MineResourceGoal** — fallback mining at 1x
6. **ExploreGoal** — fallback

### Scrambler
1. **SurviveGoal** (hp=40)
2. **EmergencyMineGoal**
3. **GetScramblerGearGoal**
4. **GetHeartsGoal** (min=3, early_urgency=500) — batch hearts before runs
5. **ScrambleJunctionGoal** — targets enemy junctions by blocking count
6. **FallbackMineGoal** → **ExploreGoal** — fallback

## Key Mechanisms

### Junction Scoring (AlignJunctionGoal)

Lower score = better target:

| Factor | Weight | Purpose |
|--------|--------|---------|
| manhattan distance | 1x | Travel cost |
| UNREACHABLE_PENALTY | +200 | Not in alignable network (>25 cells from friendly) |
| CLAIMED_PENALTY | +15 | Another aligner targeting it |
| ENEMY_AOE_PENALTY | +8 | Within 10 cells of enemy junction |
| FUTILE_REALIGN | +20*n | Contested n times |
| frontier_distance * weight | +1.0/3.0 | Distance beyond safe zone (1.0 early, 3.0 after step 2000) |
| EXPANSION_BONUS | -2/junction | Brings more neutrals into alignable range (max -15) |

Results cached 5 ticks.

### SurviveGoal Logic

```
retreat if HP < max(
    steps_to_safety + 20 + (10 if enemy_aoe) + (hearts * 5),
    hp_threshold   # per-role floor: aligner=40, miner=25, scrambler=40
)
```

Force retreat if `steps_to_safety > max_safe_distance` (aligners: 30 cells).

## Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `miner` | -1 (auto: 3) | Miner count |
| `aligner` | -1 (auto: 3) | Aligner count |
| `scrambler` | -1 (auto: 2) | Scrambler count |
| `scout` | 0 | Scout count |
| `stem` | 0 | Stem agents (dynamic role selection) |
| `trace` | 0 | Debug tracing (0=off, 1=decisions, 2=verbose) |
| `trace_agent` | -1 | Trace only this agent_id |
| `aggressive_hp` | 0 | Lower HP thresholds |
| `disable_role_switching` | 0 | Disable dynamic switching |
| `deposit_threshold` | 100 | Deposit cargo at this % capacity |

## Architecture

```
Observation -> ObsParser -> StateSnapshot -> Goal Planner -> Action
                               |
                          EntityMap (persistent map, synthetic wall expiry 500 steps)
                               |
                          Navigator (A* pathfinding, max 5000 iterations)
```

### Files

| File | Purpose |
|------|---------|
| `policy.py` | Entry point, role distribution, HP thresholds |
| `goals/aligner.py` | Junction targeting, frontier penalty, scoring |
| `goals/survive.py` | HP retreat, `_hp_threshold` floor, `max_safe_distance` |
| `goals/shared.py` | GetHeartsGoal, EmergencyMineGoal, FallbackMineGoal |
| `goals/gear.py` | GetGearGoal base class |
| `goals/scrambler.py` | ScrambleJunctionGoal |
| `goals/miner.py` | Mining, adaptive thresholds, bottleneck detection |
| `context.py` | Per-tick state, StateSnapshot |
| `navigator.py` | A* pathfinding |
| `entity_map.py` | Persistent map tracking |
| `obs_parser.py` | Observation parsing |

### Performance Optimizations (v88+)
- Precomputed observation mask offsets (cached on first call)
- Type-indexed entity queries: O(1) vs O(n) for `find()`
- A* single-goal heuristic fast path + inlined traversability
- 5-tick `_find_best_target` cache (80% reduction in O(n*m) scoring)
- Result: timeouts 51→0
