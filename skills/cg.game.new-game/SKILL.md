---
name: cg.game.new-game
description:
  Use when creating a new mettagrid game. Redirects to the cogame template repo which has the full design-first
  workflow, engine docs, and build skills built in.
---

# New Game

New mettagrid games are built as standalone repos using the
[cogame template](https://github.com/Metta-AI/cogame). Do not build new games inside the metta monorepo.

## Steps

1. **Create your repo from the template:**

   ```bash
   gh repo create <your-org>/cogame-<name> --template Metta-AI/cogame --private
   git clone git@github.com:<your-org>/cogame-<name>.git
   cd cogame-<name>
   ```

2. **Open Claude Code in the new repo.** The game-building skills ship with the template and are discovered
   automatically:
   - `cg.game.new-game` — design contract, engine capability check, variant planning
   - `cg.game.build-game` — scaffold, implement, test, asset integration
   - `cg.game.core-mechanics` — handler/event/mutation implementation patterns
   - `cg.game.generate-assets` — sprite generation and atlas integration
   - `cg.game.variant-tree` — variant decomposition and testing

3. **Run `/cg.game.new-game` from inside the cloned repo** to start the design-first workflow.

## What the template includes

- Game scaffolding (`src/`, `tests/`, CLI entrypoint)
- All `cg.game.*` skills in `skills/`
- MettaGrid engine docs (`docs/mettagrid/`)
- CoGames framework docs (`docs/MAKING_A_COGAME.md`, `docs/TECHNICAL_MANUAL.md`)
- `.claude/` and `.codex/` configured for skill discovery

## Existing games in the monorepo

Games already in `packages/cogames/src/cogames/games/` (territories, overcogged, hunger, etc.) stay where they are.
Use `cg.game.build-player` from the metta repo for those — it still lives here. This redirect applies only to
**new** game development.
