---
name: cg.game.new-game
description: >-
  Use when creating a new mettagrid game. Redirects to the canonical
  standalone-game workflow: make a `cogame-*` fork of `Metta-AI/cogame`,
  then build the game there with the full design-first workflow.
---

# New Game

New mettagrid games are built in standalone `cogame-*` repos that fork
[Metta-AI/cogame](https://github.com/Metta-AI/cogame). Do not build new games inside the metta monorepo.
If the game already exists and just needs a compat migration, use `cg.game.upgrade-game` instead.

## Carry Forward Recent Lessons

Before you hand off to the fork workflow, make sure the design-first pass answers these questions:

- Communication-first social games: if the game is really about accusation, negotiation, alliance, or hidden-role
  deduction, decide up front whether it should use `talk` instead of overloading vibes or movement. Define speaking
  windows, public vs private channels, evidence surfaces, and how meetings are timeboxed so discussion does not drag.
- Canonical variants: use the existing shared variant tree/registry on current `main` instead of inventing a bespoke
  variant framework or resolver.
- Shared-surface discipline: keep game-specific behavior inside the game package. Only touch shared surfaces such as
  `play.py`, global registries, CI, renderer core, or stats writers when the abstraction clearly serves multiple games.
- Co-op clarity: for kitchen, hunger, or other resource-chain games, define which state is canonical and which UI is
  summary only. Avoid duplicate queue/ticket style state unless one side is derived, and make held items, order
  pressure, and role responsibilities readable by default.
- Standalone intent: the default plan is a real `cogame-*` fork plus a thin Metta/Cogames integration PR, not a
  monorepo-first implementation.
- Shipping shape: expect semantic PR slices such as engine hooks, game core/variants, audits/recipes, and policy or talk
  follow-ups instead of one giant base PR.

## Steps

1. **Create your repo as a fork of `Metta-AI/cogame`:**

   ```bash
   gh repo fork Metta-AI/cogame --org <your-org> --fork-name cogame-<name> --clone
   cd cogame-<name>
   ```

   Make it a real fork, not just a repo copied from the template. The point is to inherit future `cogame` updates
   cleanly.

2. **Open Claude Code in the new repo.** The game-building skills ship with the fork and are discovered automatically:
   - `cg.game.new-game` — design contract, engine capability check, variant planning
   - `cg.game.build-game` — scaffold, implement, test, asset integration
   - `cg.game.core-mechanics` — handler/event/mutation implementation patterns
   - `cg.game.generate-assets` — sprite generation and atlas integration
   - `cg.game.variant-tree` — variant decomposition and testing

3. **Run `/cg.game.new-game` from inside the cloned repo** to start the design-first workflow.

## What the fork includes

- Game scaffolding (`src/`, `tests/`, CLI entrypoint)
- All `cg.game.*` skills in `skills/`
- MettaGrid engine docs (`docs/mettagrid/`)
- CoGames framework docs (`docs/MAKING_A_COGAME.md`, `docs/TECHNICAL_MANUAL.md`)
- `.claude/` and `.codex/` configured for skill discovery

## Host-Side Follow-Through

The standalone game repo owns the game. If Metta needs host-side support afterward, keep that PR thin:

- add the optional-install/runtime-discovery entry in `cogames`
- re-export the matching extra in `metta` so `metta install <game>` works
- add a recipe bridge only when the standalone package cannot expose the surface directly yet

Do not treat older in-tree game locations as the source of truth. Games such as Overcogged and Hunger have already moved
to standalone `cogame-*` repos, and future game-design work should happen there rather than back in the monorepo.
