---
name: cg.game.upgrade-player
description:
  Use when a CoGames player, policy, or agent repo must be migrated to a new compat version or environment contract,
  especially after observations, actions, tags, feature IDs, mission imports, or package ownership changed and the old
  path should be removed rather than shimmed.
---

# Upgrade Player

Port a player repo to the current game contract. Do not keep old observation names, imports, feature paths, or
compatibility branches alive.

**Announce at start:** "I'm upgrading the player to the new compat contract, validating it, then sweeping related player
repos."

## Workflow

1. Verify the current contract on `main` in the owner repo. If the game moved to `cogame-*`, treat that repo as the
   source of truth.
2. Search the player repo for old observations, feature IDs, action names, tag names, imports, mission names, comments,
   and tests.
3. Replace the old surface with the new one only. Reconstruct derived state from new tokens when needed; do not branch
   around old inputs.
4. Move shared migration helpers upstream if multiple players need them.
5. Update tests to assert the new surface and, where useful, absence of the old lookup path.
6. Run targeted checks first, then the repo's normal validation command.
7. Sweep other affected player repos and verify default branches after merge.

## Useful Commands

```bash
git pull
git show origin/main:path/to/file | rg -n "old_name|new_name|old_import|new_import"
gh pr list --repo Metta-AI/<repo> --state all --search "<game or compat keyword>"
rg -n "old_obs_name|old_action_name|old_import_path|old_mission_name" .
python -m ruff check <touched files>
python -m pytest <targeted tests> -q
```

## What To Prove

| Phase    | Proof                                               |
| -------- | --------------------------------------------------- |
| Contract | exact old-to-new mapping and owner repo             |
| Audit    | no stale callsites remain in the player             |
| Port     | no backwards-compatible branch remains              |
| Tests    | new contract is asserted                            |
| Sweep    | related player repos are merged, updated, or queued |

## Integration

- **Uses:** `cg.game.map-mechanics`, `cb.review-main`, `db.test-triage`
- **Pairs with:** `cg.game.upgrade-game`, `cg.game.build-player`, `cf.bop-it`
