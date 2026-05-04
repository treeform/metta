# Surface: Standings

> Every leaderboard, ranking table, and competitive position indicator across the Observatory — consistent patterns at every level of the hierarchy.

## What this surface covers

Standings are a cross-cutting surface appearing within Leagues (UnifiedLeaderboard in league cards, DivisionLeaderboard in division detail), Rounds (round standings), and You (standings rail). This surface defines the shared visual patterns: medal colors, opacity caps, "You" highlighting, and clickable player/policy names.

## What changed (Leagues UX Restructure)

### UnifiedLeaderboard (`ux-new-components`)
- Spans all divisions in a league with division divider headers
- Medal colors: gold (#1 `--ink-gold`), silver (#2 `--fg-subtle`), terracotta (#3 `--ink-terracotta`) on rank + name + score
- Opacity cap: max 0.9, floor at 0.65 after rank 10
- `row-mine` class: bold weight and slightly larger name text (1.05em), always at max opacity (0.9) regardless of rank

### DivisionLeaderboard (`ux-division-leaderboard`)
- Full rewrite for single-division standings
- Adds "Rounds played" column
- Same medal colors, opacity cap floors at 0.5 after rank 10
- Player names clickable → Player Profile

### useMineIds hook (`ux-skeletons-hooks`)
- Extracted from inline useMemo for stable identity across components
- Provides the Set of player/policy IDs belonging to the current user
- Used by all standings tables for "You" row highlighting

## Contributing PRs

| PR | What it adds |
|----|-------------|
| [#12422](https://github.com/Metta-AI/metta/pull/12422) `maxwell/leagues-index` | UnifiedLeaderboard component |
| [#12423](https://github.com/Metta-AI/metta/pull/12423) `maxwell/league-division-index` | DivisionLeaderboard rewrite |
| [#12425](https://github.com/Metta-AI/metta/pull/12425) `maxwell/you-highlighting` | useMineIds hook, row-mine applied to all leaderboards |

## API endpoints

| Endpoint | Used by |
|----------|---------|
| `GET /v2/divisions/{id}/leaderboard` | useDivisionLeaderboard (both leaderboard components) |
| `GET /v2/league-policy-memberships` | "You" row identification |

## Design principles

- **Medal colors on all three elements**: Rank number, player name, AND score all get the medal color for top 3. Not just the rank badge.
- **Opacity cap at 0.9**: Never full white — the harshness was distracting against the cream broadsheet background.
- **"You" rows break the opacity rule**: Always at maximum opacity (0.9) with bold weight and slightly larger name text (1.05em), regardless of rank position.
- **Two implementations, one pattern**: UnifiedLeaderboard (cross-division) and DivisionLeaderboard (single) share the visual language but differ in data scope and density.
