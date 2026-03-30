# Freeplay Matching Redesign

## Summary

Replace the all-pairs `PairingReferee` in freeplay competition pools with a new `FreeplayReferee` that gives each policy a fixed match budget (20 games), selects partners randomly from latest-version policies only, and stops provisioning after budget is exhausted.

## Context

Current freeplay (e.g. `beta-cvc`) uses `PairingReferee` for the competition pool, which generates O(n^2) all-pairs matchups. As policies accumulate, match volume grows quadratically and there's no natural stopping point. Partners aren't fairly distributed, making the leaderboard misleading.

## Design

### New `FreeplayRefereeBase` class

Location: `app_backend/src/metta/app_backend/tournament/referees/freeplay.py`

Extends `RefereeBase`. Configuration:
- `game: GameEnvGenerator` - the game to play
- `match_configurations: list[list[int]]` - agent split configs to rotate through
- `matches_per_player: int = 20` - budget per policy

`get_matches_to_schedule(players, match_counts, limit)`:
1. Compute per-player total completed + in_progress from `match_counts` (sum across all keys containing that player)
2. Identify "latest version" players: group by `policy_id`, keep only the player with highest `version`. Non-latest players are ineligible as partners but still count toward their own budget.
3. For each player under budget, pick a random eligible partner (latest-version, not self)
4. Assign match config by cycling through `match_configurations` based on the player's completed count
5. Return `MatchRequest` list, respecting `limit`

### Latest-version filtering

`PoolPlayer` has `policy_version_id` -> `PolicyVersion` which has `policy_id` and `version`. The referee receives `players: list[PoolPlayer]` with `policy_version` eagerly loaded.

Group players by `policy_version.policy_id`. For each group, the player whose `policy_version.version` is highest is the "latest". Only latest players are eligible as partners. A non-latest player (e.g. slanky:v10 when v11 exists) still plays its remaining budget matches but only gets partnered with latest-version policies.

### Per-player match counting

The existing `MatchCounts` dict is keyed by `(tuple_of_player_ids, tuple_of_assignments)`. To get per-player totals, iterate all keys and sum entries where the player appears in the player tuple. This avoids changing the base commissioner's `_get_match_counts`.

### CVC variants

In `referees/cvc.py`, add `CvcFreeplayReferee(FreeplayRefereeBase)` using the existing `CVC_GAME` and `CVC_PAIRING_CONFIGURATIONS`.

In `beta_cvc.py`, swap competition pool referee from `CvcPairingReferee` to `CvcFreeplayReferee` (and v2 variant).

### What doesn't change

- Qualifying pool (selfplay) stays the same
- Promotion logic in `BetaCommissioner.get_membership_changes` stays the same
- Submission flow stays the same
- Scoring stays the same
- No DB schema changes needed

### Future work (not in this change)

- Whitelist/blacklist of partner policies on submission
- Rename "tournament" to something else for freeplay in UI/API
- Daily tournament seasons with fixed entrants
- Two entries per submitter limit
- Named submissions

## Files to modify

1. **New**: `app_backend/src/metta/app_backend/tournament/referees/freeplay.py` - `FreeplayRefereeBase`
2. **Edit**: `app_backend/src/metta/app_backend/tournament/referees/cvc.py` - add `CvcFreeplayReferee`
3. **Edit**: `app_backend/src/metta/app_backend/tournament/commissioners/beta_cvc.py` - swap referee
4. **Edit**: `app_backend/src/metta/app_backend/tournament/commissioners/base.py` - ensure `policy_version` is loaded on `PoolPlayer` for referee access (if not already)
