---
name: cg.game.upgrade-game
description:
  Use when a CoGames game or environment contract must be migrated to a new compat version, especially after
  observations, actions, tags, mission ownership, package layout, or install surfaces changed and the standalone game
  plus host integrations must be updated together without backwards-compatibility shims.
---

# Upgrade Game

Land the environment contract in the owner repo first, then keep host integrations thin.

**Announce at start:** "I'm upgrading the game contract in the owner repo, then updating host integrations and
coordinating downstream players."

## Workflow

1. Identify the owner repo: standalone `cogame-*`, `cogames`, `metta`, or shared engine surface.
2. List the blast radius: owner repo, host integrations, recipes, install bridges, and downstream player repos.
3. Port the owner repo contract first: missions, variants, observations, actions, tags, imports, and contract tests.
4. Update thin host integrations next: optional installs, runtime discovery, recipes, agent glue, and training surfaces.
5. Coordinate downstream player PRs with dependency notes.
6. Validate owner and host repos with the smallest meaningful checks, then normal repo commands.
7. After merge, inspect default branches; a green PR is not the same as landed content.

## Guardrails

- Do not revive deleted in-tree game files after a standalone split.
- Do not spread game logic across `metta` or `cogames` when it belongs in the `cogame-*` package.
- Do not leave compatibility aliases for old observations, actions, tags, or imports.

## Useful Commands

```bash
git pull
gh pr list --repo Metta-AI/<repo> --state all --search "<game or compat keyword>"
git show origin/main:path/to/file | rg -n "old_name|new_name|old_import|new_import"
```

## Layer Ownership

| Layer        | Responsibility                                        |
| ------------ | ----------------------------------------------------- |
| Owner repo   | game/env contract and contract tests                  |
| `cogames`    | optional install and runtime discovery glue           |
| `metta`      | thin recipes, agent/training integration, host wiring |
| Player repos | downstream migration to the new surface               |

## Integration

- **Uses:** `cg.game.map-mechanics`, `cb.review-main`
- **Pairs with:** `cg.game.upgrade-player`, `cg.game.new-game`, `cf.bop-it`
