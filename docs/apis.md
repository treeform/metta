# Observatory API Reference

> Every public API endpoint consumed by the Observatory v2 frontend.

Last updated: 2026-05-01 (Leagues UX Restructure, branch `maxwell/leagues-polish`)

All calls are proxied through `/api/observatory{path}` on the frontend. The `apiGet`, `apiPost`, and `apiPatch` helpers in `shared.tsx` handle routing and error parsing.

---

## System & Catalog

### GET /v2/schema
Returns entity counts for sidebar badges and overview.
- **Response**: `V2SchemaResponse`
- **Params**: `include_counts` (boolean)
- **Called from**: `useV2ExplorerData.ts` (initial load)

### GET /v2/env-configs
- **Response**: `V2EnvConfigRow[]`
- **Params**: `limit` (default 100, max 500)
- **Called from**: `useV2ExplorerData.ts`

### GET /v2/env-configs/{env_config_id}
- **Response**: `V2EnvConfigDetail`
- **Called from**: `EnvConfigLink.tsx` (popover on hover)

### GET /v2/policy-versions
- **Response**: `V2PolicyVersionRow[]`
- **Params**: `limit`, `q` (search), `mine` (boolean)
- **Called from**: `useV2ExplorerData.ts` (all, limit=200), `useMyOverview.ts` (mine=true)

### GET /v2/games
- **Response**: `GamePublic[]`
- **Called from**: `useV2ExplorerData.ts`

### GET /v2/games/{game_id}
- **Response**: `GamePublic`

### GET /v2/mods
- **Response**: `ModPublic[]`
- **Params**: `game_id` (optional)
- **Called from**: `useV2ExplorerData.ts`

### GET /v2/mods/{mod_id}
- **Response**: `ModPublic`

### GET /v2/mod-env-configs
- **Response**: `ModEnvConfigPublic[]`
- **Params**: `mod_id`, `env_config_id` (optional)
- **Called from**: `useV2ExplorerData.ts`

---

## Leagues

### GET /v2/leagues
- **Response**: `LeaguePublic[]`
- **Params**: `game_id` (optional)
- **Called from**: `useV2ExplorerData.ts`

### GET /v2/leagues/{league_id}
- **Response**: `LeaguePublic`

### GET /v2/leagues/{league_id}/division-ladder
Returns division names and member counts for the standings sidebar.
- **Response**: `DivisionLadderEntryPublic[]`
- **Called from**: `useLeagueLadders.ts`

### GET /v2/league-submissions
- **Response**: `LeagueSubmissionPublic[]`
- **Params**: `league_id`, `player_id`, `policy_version_id` (all optional)
- **Called from**: `useV2ExplorerData.ts`, `useMyOverview.ts` (filtered by player_id)

### POST /v2/league-submissions
Submit a policy to a league.
- **Request**: `V2CreateLeagueSubmissionRequest` (league_id, policy_version_id, player_id, preferences, notes)
- **Response**: `LeagueSubmissionPublic`
- **Called from**: `SubmitPolicyForm.tsx`

### GET /v2/leagues/{league_id}/visibility
- **Response**: `V2LeagueVisibilitySettings`
- **Called from**: Admin/commissioner tools

### POST /v2/leagues/{league_id}/visibility
- **Request**: `V2UpdateLeagueVisibilityRequest`
- **Response**: `V2LeagueVisibilitySettings`

---

## Divisions

### GET /v2/divisions
- **Response**: `DivisionPublic[]`
- **Params**: `league_id` (optional)
- **Called from**: `useV2ExplorerData.ts`

### GET /v2/divisions/{division_id}
- **Response**: `DivisionPublic`

### GET /v2/divisions/{division_id}/leaderboard
Division standings with optional recent round history.
- **Response**: `LeaderboardEntryPublic[]`
- **Params**: `include_recent_rounds` (int, default 0)
- **Called from**: `useDivisionLeaderboard.ts`, `DivisionDetail.tsx` (include_recent_rounds=200)

---

## Rounds & Pools

### GET /v2/rounds
- **Response**: `RoundListPublic` (entries array + total_count + pagination)
- **Params**: `league_id`, `division_id`, `status`, `limit` (default 25, max 200), `offset`
- **Called from**: `useV2ExplorerData.ts` (limit=200), `DivisionDetail.tsx` (by division_id, limit=200)

### POST /v2/rounds
Create a new round (team only).
- **Request**: `V2CreateRoundRequest`
- **Response**: `RoundPublic`
- **Called from**: `V2ExplorerRoundComponents.tsx` (CreateRoundForm)

### GET /v2/rounds/{round_id}
Full round detail including pools and results.
- **Response**: `RoundDetailPublic` (includes pools[], results[])
- **Called from**: `RoundDetail.tsx`

### GET /v2/pools
- **Response**: `PolicyPoolPublic[]`
- **Params**: `round_id`, `limit` (default 200, max 1000), `offset`
- **Called from**: `useV2ExplorerData.ts`

### GET /v2/pools/{pool_id}
Pool detail with entries.
- **Response**: `PoolDetailPublic` (includes entries[])
- **Called from**: `PoolDetail.tsx`, `RoundDetail.tsx` (per-pool lazy load)

---

## League Policy Memberships

### GET /v2/league-policy-memberships
- **Response**: `LeaguePolicyMembershipPublic[]`
- **Params**: `league_id`, `division_id`, `policy_version_id`, `player_id`, `active_only`, `champions_only`
- **Called from**: `useV2ExplorerData.ts`, `useMyOverview.ts` (by player_id)

### POST /v2/league-policy-memberships
Place a policy in a division (commissioner).
- **Request**: `V2CreateLeaguePolicyMembershipRequest`
- **Response**: `LeaguePolicyMembershipPublic`

### PATCH /v2/league-policy-memberships/{id}
Update membership (champion promotion, etc).
- **Request**: `V2UpdateLeaguePolicyMembershipRequest`
- **Response**: `LeaguePolicyMembershipPublic`

---

## Competition Events

### GET /v2/competition-events
Feed events (round completions, placements, policy issues).
- **Response**: `CompetitionEventPublic[]`
- **Params**: `league_id`, `division_id`, `round_id`, `event_type`, `audience` (public/player), `player_id`, `user_id`, `policy_version_id`, `limit` (default 50)
- **Called from**: `useV2ExplorerData.ts` (audience=public), `useMyOverview.ts` (audience=player)

---

## Episode Requests

### GET /v2/episode-requests
- **Response**: `V2EpisodeRequestRow[]`
- **Params**: `mod_id`, `player_id`, `pool_id`, `limit` (default 200, max 1000), `offset`
- **Called from**: `useV2ExplorerData.ts`, `RoundDetail.tsx` (per-pool)

### GET /v2/episode-requests/{episode_request_id}
Single episode request by ID. Used when request isn't in pre-loaded context.
- **Response**: `V2EpisodeRequestRow`
- **Called from**: `EpisodeRequestDetail.tsx` (fallback fetch)

### POST /v2/episode-requests
Create episode requests.
- **Request**: `V2CreateEpisodeRequestRequest`
- **Response**: `V2EpisodeRequestRow[]`

---

## Players (non-v2)

### GET /players
- **Response**: `PlayerResponse[]`
- **Called from**: `useMyOverview.ts`

### POST /players
- **Request**: `PlayerCreateRequest` (name)
- **Response**: `PlayerResponse`
- **Called from**: `PlayerSelector.tsx`, `YouTab.tsx` (onboarding)

### POST /players/{player_id}/default
Set default player.
- **Response**: `PlayerResponse`
- **Called from**: `PlayerSelector.tsx`

---

## Tournament

### GET /tournament/seasons
List all seasons.
- **Response**: `SeasonPublic[]`
- **Called from**: Layout (season dropdown), page redirect

### GET /tournament/seasons/{seasonName}
Season detail.
- **Response**: `SeasonPublic`
- **Called from**: Layout, all season pages

### GET /tournament/seasons/{seasonName}/versions
Historical season snapshots.
- **Response**: `SeasonVersionPublic[]`
- **Called from**: `SeasonSelect.tsx` (version dropdown)

### GET /tournament/seasons/{seasonName}/stages
Stage definitions for a season.
- **Response**: `StagePublic[]`
- **Called from**: `getSeasonStageContext` (used everywhere)

### GET /tournament/seasons/{seasonName}/progress
Stage completion status.
- **Response**: `SeasonProgressPublic`
- **Called from**: `getSeasonStageContext` (used everywhere)

### GET /tournament/seasons/{seasonName}/policies
All policies in a season.
- **Response**: `SeasonPolicyPublic[]`
- **Params**: `mine` (boolean)
- **Called from**: Players tab, matches, freeplay, layout (mine=true for chart/standing)

### GET /tournament/seasons/{seasonName}/leaderboard/{type}/{poolName}
Stage leaderboard by type.
- **Response**: `LeaderboardEntryPublic[]`
- **Params**: `type` = `policy` | `score-policies` | `team`
- **Called from**: `StageLeaderboard.tsx`, layout podiums, `TournamentStageChart`, players score calc

### GET /tournament/seasons/{seasonName}/freeplay-results
Freeplay results with percentile scores.
- **Response**: `FreeplayResultPublic[]`
- **Params**: `all_versions` (boolean)
- **Called from**: `FreeplayResults.tsx`, `FreeplayStanding.tsx`

### GET /tournament/seasons/{seasonName}/matches
Matches for a season.
- **Response**: `MatchListPublic` (entries + total_count + pagination)
- **Params**: `limit` (default 50), `offset`, `pool_names[]`, `policy_version_ids[]`
- **Called from**: Matches tab, `FreeplayResults.tsx` (inline)

### GET /tournament/seasons/{seasonName}/teams
Team compositions for a season.
- **Response**: `TeamPublic[]`
- **Params**: `pool_name`, `limit`, `offset`
- **Called from**: Teams tab, players score calc

### GET /tournament/matches/{matchId}
Single match detail.
- **Response**: `MatchDetailPublic`
- **Called from**: Match detail page

### GET /tournament/matches/{matchId}/{policyVersionId}/artifacts/{type}
Match artifacts (logs, replays).
- **Response**: artifact content
- **Called from**: `MatchLogs.tsx` (on-demand)

### POST /tournament/seasons/{seasonName}/submissions
Submit a policy to a season.
- **Request**: `{ policy_version_id }`
- **Response**: `SubmissionPublic`
- **Called from**: `SubmitForm.tsx`

### POST /tournament/seasons/{seasonName}/start
Start a tournament season (team members only).
- **Called from**: `StartTournamentButton.tsx`

### GET /tournament/compat-versions
Available compat versions for season creation.
- **Response**: `string[]`
- **Called from**: `SeasonSelect.tsx`

---

## Frontend Navigation Links

Client-side routes (not API calls):
- `/observatory/policies/versions/{policy_version_id}` — v1 policy detail page
- `/observatory/episodes/{episode_id}` — Episode viewer
- `/observatory/v2#tab={tab}&detail={type}:{id}` — v2 hash-based navigation
- `/observatory/tournament/{seasonName}` — Tournament season detail
- `/observatory/tournament/{seasonName}/players` — Players tab
- `/observatory/tournament/{seasonName}/matches` — Matches tab
- `/observatory/tournament/{seasonName}/teams` — Teams tab
- `/observatory/tournament/matches/{matchId}` — Match detail (not season-scoped)
- `/observatory/freeplay/{seasonName}` — Freeplay-mode seasons (same components, different base path)

---

## Data Loading Pattern

The main explorer loads 14 concurrent API calls on initialization (`useV2ExplorerData.ts`):
schema, env-configs, policy-versions, games, mods, mod-env-configs, leagues, divisions, league-submissions, league-policy-memberships, competition-events, rounds, pools, episode-requests.

Individual detail views lazy-load additional data (round details, pool details, per-pool episodes, division leaderboards) as the user navigates deeper.
