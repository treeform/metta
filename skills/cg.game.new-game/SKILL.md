---
name: cg.game.new-game
description: >-
  Use when creating a new mettagrid game. Redirects to the canonical standalone-game workflow: make a `cogame-*` fork of
  `Metta-AI/cogame`, then build the game there with the full design-first workflow.
---

# New Game

New mettagrid games belong in standalone `cogame-*` repos forked from
[Metta-AI/cogame](https://github.com/Metta-AI/cogame). Do not start new games inside the metta monorepo. For existing
game migrations, use `cg.game.upgrade-game`.

## Start The Fork

```bash
gh repo fork Metta-AI/cogame --org <your-org> --fork-name cogame-<name> --clone
cd cogame-<name>
```

Use a real fork so future `cogame` updates can merge cleanly. Open the new repo and run its local `/cg.game.new-game`
workflow; the fork includes the game-building skills, mettagrid docs, CoGames docs, and skill discovery config.

## Design Checks

Before handing off to the fork workflow, settle these points:

- Communication-heavy games: decide whether mechanics need `talk`; define windows, public/private channels, evidence,
  and meeting timeboxes.
- Variants: use the current shared variant tree/registry instead of a bespoke resolver.
- Shared surfaces: keep game-specific logic inside the game package; touch host registries, renderer, stats, or CI only
  when the abstraction serves multiple games.
- Co-op/resource games: define canonical state versus UI summary, avoid duplicate queue/ticket state, and make held
  items, pressure, and roles readable.
- Shipping shape: expect semantic PR slices such as engine hooks, game core/variants, audits/recipes, and policy or talk
  follow-ups.

## Host Follow-Through

The standalone repo owns the game. Keep any metta-side support thin:

- optional-install/runtime-discovery entry in `cogames`
- matching `metta install <game>` extra
- recipe bridge only when the package cannot expose the surface directly yet

Do not treat older in-tree locations as source of truth; game-design work should stay in standalone `cogame-*` repos.
