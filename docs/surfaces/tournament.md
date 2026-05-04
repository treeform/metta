# Surface: Tournament

> The competitive evaluation pipeline — seasons of ranked matches where policies are scored, compared, and eliminated across stages.

## What this surface covers

The tournament section at `/observatory/tournament` and `/observatory/freeplay`: season listing and selection, season detail with stage progression, per-stage leaderboards, policy submission, match browsing and detail, team composition views, and freeplay results with percentile scoring. Two modes share the same codebase: **tournament** (team-based, multi-stage elimination) and **freeplay** (continuous evaluation, percentile scores).

## Pages and user flows

### Season Selection

**Route:** `/observatory/tournament` (redirects to default season)

Season dropdown in the layout header filters by mode (tournament vs freeplay). Version dropdown shows historical season snapshots. Team members see "Internal Actions": season visibility toggle, compat version updates, and "roll" (create new season).

### Season Detail

**Route:** `/observatory/tournament/{seasonName}`

The main season view. Left sidebar shows:
- Season title with status badge (Not started / In progress / Complete)
- Entrant count (active/total)
- `StageProgress` — vertical list of stages with status icons (checkmark/pulse/circle), completion percentages, top 2 policies per completed stage, and a Final Standing podium (top 5)
- `TournamentStanding` or `FreeplayStanding` — the user's personal placement summary with rank, score, and submit button
- `TournamentStageChart` — multi-line chart of policy scores across stages

Content area depends on mode:
- **Tournament mode**: `StageLeaderboard` showing policy, team, or score-policies rankings depending on stage type. Three table variants: policy_eval (rank + policy + score), team_eval (rank + team + score + alive/eliminated), score_policies (rank + policy + placement sum + team ranks with penalty indicators).
- **Freeplay mode**: `FreeplayResults` with a sortable/filterable policy table. Columns: policy name, status (Retired/Qualifying/Active/Complete), score (p95 + percentile bar + stddev), p10-p90 range, matches (completed + failed), remaining. Sort by recent, stage, or performance. Expandable detail rows with match breakdowns. Selecting a row filters the embedded matches view below.

`LiveRefresh` auto-refreshes every 30s when any stage is active.

### Players Tab

**Route:** `/observatory/tournament/{seasonName}/players`

Full sortable table of all policies with per-stage score columns. Each stage cell shows VoR score + percentile sparkline + match count. Expandable rows with per-stage percentile bars, score ranges, and links to matches. Focus checkboxes per policy drive chart highlighting. "You" badge on the user's own policies. Admin-only "Retire" button.

Entry pool section (if the season has one) lists policies sorted by entry time. Submit form with policy version picker for team members.

### Matches Tab

**Route:** `/observatory/tournament/{seasonName}/matches`

Paginated match list (50 per page) with pool and player multi-select filters. Active filter chips show current selections. Each match row links to match detail.

### Match Detail

**Route:** `/observatory/tournament/matches/{matchId}`

Match header with ID, status badge, season link, pool name, and time. Players table with policy (linked), agent count, and color-coded score (green positive, red negative). Failed matches show error type badge + error message. Expandable pod logs for failed matches with job IDs.

### Teams Tab

**Route:** `/observatory/tournament/{seasonName}/teams`

Table grouped by team composition (unique policy combinations). Per-stage columns show score + match count + Alive/Eliminated badge. Selected stage column highlighted.

## API endpoints

| Endpoint | Method | Used by |
|----------|--------|---------|
| `GET /tournament/seasons` | GET | Layout, season redirect |
| `GET /tournament/seasons/{name}` | GET | Layout, all pages |
| `GET /tournament/seasons/{name}/versions` | GET | SeasonSelect (version dropdown) |
| `GET /tournament/seasons/{name}/stages` | GET | Stage context (everywhere) |
| `GET /tournament/seasons/{name}/progress` | GET | Stage context (everywhere) |
| `GET /tournament/seasons/{name}/policies` | GET | Players, matches, freeplay |
| `GET /tournament/seasons/{name}/policies?mine=true` | GET | Layout, players, standing |
| `GET /tournament/seasons/{name}/leaderboard/{type}/{pool}` | GET | StageLeaderboard, podiums, chart |
| `GET /tournament/seasons/{name}/freeplay-results` | GET | FreeplayResults, FreeplayStanding |
| `GET /tournament/seasons/{name}/matches` | GET | Matches page, freeplay inline |
| `GET /tournament/seasons/{name}/teams` | GET | Teams page, players score calc |
| `GET /tournament/matches/{id}` | GET | Match detail |
| `GET /tournament/matches/{id}/{pvId}/artifacts/{type}` | GET | Match logs (on-demand) |
| `POST /tournament/seasons/{name}/submissions` | POST | SubmitForm |
| `POST /tournament/seasons/{name}/start` | POST | StartTournamentButton |
| `GET /tournament/compat-versions` | GET | SeasonSelect |

## Contributing PRs

Pre-existing surface — not part of the Leagues UX Restructure. Maintained by Kyle, Yatharth, and others.
