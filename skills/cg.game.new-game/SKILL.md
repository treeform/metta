---
name: cg.game.new-game
description:
  Use when creating a new mettagrid game from scratch. Walks through game design, engine capability mapping, variant
  decomposition, and incremental implementation with testing at each layer.
---

# New Game

## Overview

Build a new mettagrid game end-to-end: from concept to playable, tested, variant-factored game. The workflow is
design-first (agree on what to build), then incremental implementation (build and test each layer before adding the
next).

**Announce at start:** "I'm using cg.game.new-game: I'll design the game with you first, map it to engine capabilities,
agree on a variant tree, then build and test each layer incrementally."

## Phase 1: Game Design

Collaborate with the user to define the game. Produce a written design covering:

1. **Game concept.** What is the game? What's the core loop? What makes it interesting for RL training?
2. **Win/lose conditions.** How do episodes end? What reward signals drive learning?
3. **Agent actions.** What can agents do? Movement, placement, interaction, role-switching.
4. **Game objects.** What entities exist on the grid? How do they behave?
5. **Map structure.** What does the grid look like? What spatial patterns matter?

### Engine Capability Check

Before committing to the design, audit what the engine can and cannot do. The design must map to mettagrid primitives.
Read the existing games (`overcogged`, `territories`, `bomberman`) and the mettagrid config layer to understand:

- **Actions:** move (with handler chain), noop, change_vibe, attack. Custom actions require C++ work.
- **Object lifecycle:** GridObjects are created via map placement or SpawnObjectMutation. Removed via
  `remove_when_empty` on ResourceDeltaMutation. `on_tick` is agent-only; use EventConfig for GridObject state changes.
- **AOE system:** Circle (Euclidean radius, pre-computed) or Cross (cardinal rays, dynamic, with blocking_filters and
  cell_object_type for spawning markers). Cross AOEs support `remove_source_after_fire` for one-shot effects.
- **Events:** Periodic timestep-based effects targeting objects by tag query. Fire BEFORE actions and AOE each tick.
- **Movement handlers:** First-match chain. Can gate on vibe, resources, target cell state. Can spawn objects
  (SpawnObjectMutation), relocate, transfer resources, attack.
- **Vibes:** Agent identity/personality. Used to gate move handler behavior (e.g., different vibe = different action on move).
- **Teams:** `team_id` and tags (e.g., `team:player`, `team:enemy`). Filter with `sharedTagPrefix("team")`.
- **Rendering:** RenderAsset matched by resources, tags, or both. First match wins. Agents use `agents/` directory
  (lowercase direction suffixes: `.n`, `.s`, `.e`, `.w`). Objects use `objects/`. Vibes use `vibe/` (32x32). Atlas
  must be rebuilt after adding sprites.

Flag engine gaps early. If a mechanic requires C++ changes, scope them as isolated extensions to existing systems
(new enum values, new config fields, new mutation types) rather than architectural changes. Keep extensions
backwards-compatible: new fields with defaults that preserve existing behavior.

## Phase 2: Variant Decomposition

Break the game into layers. Each variant adds one mechanic on top of the base game or a prior variant. Agree on:

1. **Base game:** The minimal playable version. Just enough to test the core loop.
2. **Variant table:** Each variant has a name, description, what it adds, and what it depends on.
3. **Implementation order:** Base first, then variants ordered by dependency. Independent variants can be built in any
   order.

The variant table is the contract. Don't start building until it's agreed upon.

## Phase 3: Incremental Build

Build each layer (base, then variants) following this cycle:

### For the base game:
1. **Engine extensions** (if needed). Implement and test in isolation with unit tests in
   `packages/mettagrid/tests/`. Run existing tests to verify no regressions.
2. **Game scaffolding.** Create `metta/games/<game>/` with `__init__.py`, `game.py`, `map.py`. Follow the overcogged
   pattern: game class extends CoGameMission, factory functions for objects, events dict, move handler chain.
3. **Registration.** Add import to `metta/games/games.py`. Create recipe at `recipes/game/<game>.py`.
4. **Tests.** Write focused tests at `tests/metta/games/<game>/test_<game>.py`. Test object placement, fuse/timer
   mechanics, damage, win/lose conditions.
5. **Headless smoke.** Run `uv run ./tools/run.py play <game> cogs=N max_steps=M render=none` to verify the game
   loads and runs without errors.
6. **Assets.** Generate sprites for objects, vibes, and agents. Verify atlas integration by running with
   `render=mettascope` and checking for "Sprite not found" warnings.

### For each variant:
1. Create `metta/games/<game>/variants/<variant>.py` extending `CoGameMissionVariant`.
2. Implement `modify_env(self, mission, env)` to mutate the MettaGridConfig in place.
3. Register in `metta/games/<game>/variants/__init__.py`.
4. Test with `make_game('<game>', variants=['<variant>'])`.
5. Headless smoke with `render=none`.
6. Test variant combinations: `variants=['variant_a', 'variant_b']`.

### Testing each layer:
- **Run tests after every change.** `uv run python -m pytest tests/metta/games/<game>/ -v`
- **Run headless before handing off.** Catches config errors that unit tests miss.
- **Test variant combinations.** Variants must compose without errors.

## Common Pitfalls

These are things that consistently caused issues during game development:

### Tick Ordering
Events fire BEFORE actions and AOE. If an event removes an object, the AOE won't see it that tick. If you need an
effect to fire and then the source to be removed, use `remove_source_after_fire` on cross AOEs or schedule removal
for the next tick.

### Mettascope Sprites
- **Agent sprites** go in `data/agents/` with lowercase direction suffixes: `<name>.n.png`, `<name>.s.png`, etc.
- **Object sprites** go in `data/objects/` at 64x64.
- **Vibe sprites** go in `data/vibe/` at 32x32.
- **Rebuild the atlas** after adding any sprite: `cd packages/mettagrid/nim/mettascope && nim c -r tools/gen_atlas.nim`
- **Verify visually** — check for "Sprite not found" warnings in mettascope output.

### Agent Naming and Teams
- All agents must have `name="agent"` for mettascope replay compatibility (it checks `typeName == "agent"`).
- Differentiate agent types by `team_id` and tags, not by name.
- Map chars use team color names: team 0 = `"agent.agent"` (alias) or `"agent.red"`, team 1 = `"agent.blue"`.

### GridObject Lifecycle
- `on_tick` is agent-only. Use EventConfig for GridObject state machines (countdowns, cleanup).
- `remove_when_empty` on ResourceDeltaMutation removes objects when all inventory resources are 0.
- SpawnObjectMutation spawns at target_location (not actor location). The agent stays in place.

### Common Mechanic Patterns

Study existing games for reusable patterns before inventing new ones:

- **Vibe-gated placement:** Agent switches vibe, then move spawns an object instead of walking. See
  `territories/variants/building.py` (wall building) and `bomberman/game.py` (bomb placement).
- **Timed object lifecycle:** Object has a countdown resource. EventConfig decrements each tick. When it reaches 0,
  a filter triggers an effect (AOE, removal, state change). See overcogged hub cooking and bomberman fuse countdown.
- **Cooldown-based replenishment:** Agent resource depleted on action, replenished by event after a countdown resource
  ticks down to 0. Two events: one decrements cooldown, one replenishes when cooldown is empty.
- **Contact interaction:** Move handler with team/tag filters applies mutations when agents collide. Use
  `sharedTagPrefix("team")` to distinguish friend from foe.
- **Short-lived visual markers:** Spawn GridObjects with `life=1` resource and a cleanup event that removes them after
  one tick via `remove_when_empty`. Useful for transient visual effects.

## Stop Conditions

- Do not implement variants before the base game runs headless without errors.
- Do not generate art before mechanics are testable.
- Do not hand off to the user without running headless yourself first.
- Do not assume engine capabilities — read existing game configs to verify what's possible.
- Do not use agent `name` for differentiation — use tags and team_id.

## Exit Criteria

- Base game and all agreed variants are implemented and tested.
- All tests pass: `uv run python -m pytest tests/metta/games/<game>/ -v`
- Headless smoke runs clean for base and each variant combination.
- Sprites render correctly in mettascope (no "Sprite not found" warnings).
- Game is registered and playable via recipe: `uv run ./tools/run.py play <game> cogs=N max_steps=M`
- Code is committed with variant tree documented.

## Integration

**Uses:** `cg.game.core-mechanics`, `cg.game.generate-assets`, `cg.game.variant-tree`, `cg.gen-sprite`

**Pairs with:** `pr.summary`, `pr.check-ci`
