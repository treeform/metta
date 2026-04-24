---
name: cg.game.upgrade-game
description:
  Use when a CoGames game or environment contract must be migrated to a new compat version, especially after
  observations, actions, tags, mission ownership, package layout, or install surfaces changed and the standalone game
  plus host integrations must be updated together without backwards-compatibility shims.
---

# Upgrade Game

## Overview

Land the contract where it is owned, then keep host integration thin. Do not revive deleted in-tree game files when the
game has moved to a standalone repo, and do not spread game logic fixes across `metta` and `cogames` when the real
owner is the `cogame-*` package.

This is the game/env side of compat migration. Use it for mission defaults, observation/action surfaces, package moves,
runtime discovery, and cross-repo coordination.

**Announce at start:** "I’m upgrading the game contract in the owner repo first, then I’ll update thin host
integrations and coordinate downstream player migrations."

## The Process

```dot
digraph upgrade_game {
  rankdir=TB; node [shape=box];
  scope [label="1. Identify owner repo and blast radius"];
  owner [label="2. Port owner repo contract"];
  host [label="3. Port thin host integrations"];
  players [label="4. Coordinate downstream players"];
  validate [label="5. Run owner + host validation"];
  verify [label="6. Verify mainline rollout"];

  scope -> owner -> host -> players -> validate -> verify;
  validate -> owner [label="contract mismatch"];
  players -> host [label="missing shared integration hook"];
}
```

## Steps

1. Identify the owner repo and the full blast radius.

   Decide where the contract actually lives now: standalone `cogame-*` repo, `cogames`, `metta`, or a shared engine
   surface. Then list every repo touched by the change: owner repo, thin host integrations, and downstream player repos.

   Verify current `main` before editing anything.

   ```bash
   git pull
   gh pr list --repo Metta-AI/<repo> --state all --search "<game or compat keyword>"
   git show origin/main:path/to/file | rg -n "old_name|new_name|old_import|new_import"
   ```

2. Port the owner repo contract first.

   Update the actual game package before touching host repos. Typical owner-repo work:
   - mission or variant defaults
   - observation/action/tag surface changes
   - package imports after repo splits
   - tests that assert the new contract and absence of the old one

   If the game moved out of the monorepo, keep the standalone repo authoritative and delete or leave deleted the old
   in-tree copies instead of reviving them.

3. Port thin host integrations next.

   After the owner repo defines the contract, update the host layers:
   - `cogames` optional install or runtime discovery entries
   - `metta` recipes, agent glue, training surfaces, or install bridges

   Keep these PRs thin. Host repos should expose the new contract, not re-implement game logic that belongs upstream.

4. Coordinate downstream player repos explicitly.

   Find every player repo that depends on the changed surface. Open or update follow-up PRs with dependency notes that
   point back to the owner-repo migration. If a player repo is already on `main`, record that and leave it alone.

5. Run owner and host validation.

   Validate each repo with the checks that actually guard that surface:
   - owner repo mission or contract tests
   - host repo targeted install or integration tests
   - CI/bootstrap fixes if the compat change altered dependencies or build requirements

   Prefer the smallest relevant suite first, then the normal repo command.

6. Verify the rollout on default branches.

   After merges, inspect `main` in the owner repo, host repos, and any critical downstream repos. Treat open green PRs
   as "ready" but not "done."

## Quick Reference

| Layer | What should live there |
| ----- | ---------------------- |
| Owner repo | Mission/env contract, package truth, contract tests |
| `cogames` | Optional install and runtime discovery glue |
| `metta` | Thin recipes, agent/training integration, host-side wiring |
| Player repos | Only the downstream migration to the new surface |
| Final check | Default branches reflect the new contract everywhere |

## Integration

**Uses:** `cg.game.map-mechanics`, `cb.review-main`

**Pairs with:** `cg.game.upgrade-player`, `cg.game.new-game`, `cf.bop-it`
