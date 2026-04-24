---
name: cg.game.upgrade-player
description:
  Use when a CoGames player, policy, or agent repo must be migrated to a new compat version or environment contract,
  especially after observations, actions, tags, feature IDs, mission imports, or package ownership changed and the old
  path should be removed rather than shimmed.
---

# Upgrade Player

## Overview

Match the player to the new contract. Do not keep old observation names, old imports, or old feature paths alive just
to make the migration easier.

Verify the real source of truth on current `main` first, then patch the player repo, then sweep any other player repos
that still depend on the stale surface.

**Announce at start:** "I’m upgrading the player to the new compat contract first, then I’ll validate it and sweep any
other affected player repos."

## The Process

```dot
digraph upgrade_player {
  rankdir=TB; node [shape=box];
  contract [label="1. Verify mainline contract"];
  audit [label="2. Find old player callsites"];
  patch [label="3. Port player to new surface"];
  tests [label="4. Update tests to new contract"];
  validate [label="5. Run repo validation"];
  sweep [label="6. Sweep other player repos"];
  verify [label="7. Verify main after merge"];

  contract -> audit -> patch -> tests -> validate -> sweep -> verify;
  validate -> patch [label="behavior mismatch"];
  sweep -> patch [label="shared helper belongs upstream"];
}
```

## Steps

1. Verify the new contract on current `main`.

   Identify the owner repo and the concrete old and new surfaces. Write a short table for yourself: old name, new
   name, and which repo owns the truth now. If the game moved to a standalone `cogame-*` repo, treat that repo as the
   source of truth instead of stale monorepo copies.

   ```bash
   REPO_ROOT=$(git rev-parse --show-toplevel)
   cd "$REPO_ROOT"
   git pull
   git show origin/main:path/to/file | rg -n "aoe_mask|territory:|old_name|new_name"
   gh pr list --repo Metta-AI/<repo> --state all --search "<game or compat keyword>"
   ```

2. Find every player callsite that still depends on the old surface.

   Search for old observation names, old feature IDs, stale imports, obsolete mission names, and stale comments or test
   assertions. If the user asked for an org-wide sweep, make a repo table with: already on main, needs PR, or already
   merged elsewhere.

   ```bash
   rg -n "aoe_mask|old_obs_name|old_action_name|old_import_path|old_mission_name" .
   ```

3. Port the player to the new surface only.

   Replace the old path instead of branching around it. Typical work here:
   - request new feature IDs or tag names
   - reconstruct derived state from the new tokens if the old surface used to hand it to you directly
   - rename parser fields, storage, helper names, and comments to the new contract
   - update imports if the game or mission moved to a standalone package

   If the change belongs in a shared helper that multiple players use, move it upstream instead of copying the same fix
   into every player repo.

4. Update tests to prove the old path is gone.

   Add or update tests that assert the new surface directly. When possible, also assert the old lookup or old token
   path is absent so the repo cannot quietly regress back into compatibility mode.

   For observation migrations, prefer parser and contract tests over broad end-to-end tests first.

5. Run the repo's real validation path.

   Run the narrowest checks first, then the repo's normal CI-equivalent command. If the compat change also broke repo
   bootstrap or CI setup, fix that in the same PR rather than leaving the branch green only on your machine.

   ```bash
   python -m ruff check <touched files>
   python -m pytest <targeted tests> -q
   python -m pytest --cov=<package> --cov-fail-under=<threshold> -q
   ```

6. Sweep other player repos that depend on the same old contract.

   Check the default branch before assuming more work is needed. Do not rely on stale PR memory. For each affected repo:
   - if `main` already contains the migration, mark it done
   - if a PR is open, update or unblock that PR
   - if nothing exists, open a focused migration PR

   Keep PR bodies explicit about dependency order when the player depends on a separate game or host-integration change.

7. Verify `main`, not just PR state.

   After merge, check the actual default-branch files in each repo to confirm the new surface landed. Treat "PR was
   green" and "merged content is on main" as different questions.

## Quick Reference

| Phase | What to prove |
| ----- | ------------- |
| Contract check | The true owner repo and exact old -> new surface mapping |
| Callsite audit | Every remaining old obs/action/tag/import path in the player repo |
| Port | The player only reads the new surface, with no backcompat branch |
| Tests | The new contract is asserted and the old path is absent |
| Validation | Targeted tests and normal repo CI command both pass |
| Repo sweep | Other affected player repos are merged, updated, or queued |
| Main check | Default branches actually contain the migration |

## Integration

**Uses:** `cg.game.map-mechanics`, `cb.review-main`, `db.test-triage`

**Pairs with:** `cg.game.upgrade-game`, `cg.game.build-player`, `cf.bop-it`
