---
name: cg.game.generate-assets
description:
  Use when a CoGames-style game is mechanically working but still has missing, placeholder, wrongly themed, or
  non-namespaced art, terrain, or atlas entries.
---

# Generate Assets

## Overview

Generate or reuse art only after the game already plays. The target is a game-local, namespaced asset set that matches
the intended theme and renders cleanly in Mettascope without `unknown` placeholders.

**Announce at start:** "I’m using cg.game.generate-assets: I’ll generate or namespace the game’s art, then prove the
atlas and render path are clean before moving on."

## Workflow

1. Start from the live game, not the prompt list. Run the current play command first and note exactly which entities are
   visually wrong: missing stations, wrong biome, placeholder sprites, mixed folders, or unreadable terrain.

2. Find the game-local asset workflow. Prefer the scripts and prompt TSV that already live with the game. Examples from
   prior branches:

   ```bash
   python metta/games/among_us/assets/scripts/generate_assets.py \
     --prompts metta/games/among_us/assets/prompts/assets.tsv

   python scripts/assetgen/generate_assets.py \
     --prompts metta/games/overcooked/assets/prompts/assets.tsv \
     --out-dir packages/mettagrid/nim/mettascope/data

   uv run python scripts/generate_assets.py \
     --prompts packages/mettagrid/nim/mettascope/data/prompts/diplomacy_assets.tsv \
     --out-dir packages/mettagrid/nim/mettascope/data
   ```

3. Namespace the assets per game. Keep assets under a game-specific folder such as `data/amongus`, `data/overcooked`, or
   `data/diplomacy`. Do not mix new sprites into shared generic folders if the game is supposed to own them.

4. Reuse nearby art when it is genuinely the right fit. Borrow or adapt existing scripts/assets from similar games when
   that keeps the visual language coherent, but localize the prompts, paths, and output names to the target game.

5. Verify the render path immediately. Add focused asset tests near `tests/metta/games/<game>/test_assets.py`, then run
   a headless and GUI smoke check. Fail the pass if the world still looks like the wrong game or if atlas warnings fall
   back to unknown placeholders.

## Exit Criteria

- Asset generation commands are checked in or documented at the game-local path.
- Source assets and atlas entries are namespaced to the target game.
- Focused asset tests pass.
- GUI/headless play shows the right biome, stations, and entities for the game.
- No `unknown` / placeholder atlas fallback remains in the target surface.

## Integration

**Uses:** `cf.bop-it`, `t.run-tests`, `db.agent-browser-layout-debug`

**Called by:** `cg.game.build-game`, `cg.game.new-game`

**Pairs with:** `cg.game.core-mechanics`, `cg.game.variant-tree`
