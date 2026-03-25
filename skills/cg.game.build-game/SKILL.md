---
name: cg.game.build-game
description:
  Use when building or overhauling a CoGames-style game end-to-end and you need one workflow that takes it from real
  game fidelity through art generation and finally into a clean variant tree.
---

# Build Game

## Overview

Run the CoGames design workflow in the only order that consistently worked in the game branches: mechanics first, art
second, variant factoring last. If any earlier stage is still red, stop and fix it before continuing.

**Announce at start:** "I’m using cg.game.build-game: I’ll lock mechanics first, then generate/namescape assets, then
factor the stable game into a variant tree."

## Workflow

1. Run `cg.game.core-mechanics`. Match the real game or prompt, shrink/fix the map if needed, and get focused tests plus
   headless/GUI play smokes green.

2. Run `cg.game.generate-assets`. Generate or reuse the right visual entities, namespace the outputs to the game, and
   prove the atlas/render path is clean.

3. Run `cg.game.variant-tree`. Only after the default game works, extract `full` plus meaningful slices into a
   dependency-closed local registry and, if needed, a curriculum tree.

4. Finish with bop-it discipline. Re-run the smallest relevant test and play/audit suite, lint the touched files, then
   commit/push/PR with the state of the game and the exact commands that passed.

## Stop Conditions

- Do not generate polished art for a mechanically wrong game.
- Do not split variants while the default game is still unstable.
- Do not claim ship-readiness from screenshots alone; require headless or audit evidence.
- If the user wants reviewable work, keep the phases in separate commits or stacked PRs instead of one giant diff.

## Exit Criteria

- The real-game fidelity concerns are addressed in mechanics and layout.
- The game-specific art is namespaced and rendered cleanly.
- The stable game exists both as the default experience and as an explicit variant tree.
- Tests, play smokes, and any available audit/headless loops are recorded in the PR.

## Integration

**Uses:** `cg.game.core-mechanics`, `cg.game.generate-assets`, `cg.game.variant-tree`, `cf.bop-it`

**Pairs with:** `pr.summary`, `pr.check-ci`
