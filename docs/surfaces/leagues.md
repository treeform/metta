# Surface: Leagues

> The complete journey from discovering what leagues exist, through understanding how they work, to seeing exactly where you rank in a division.

## What this surface covers

The Leagues tab and all drill-down views within: game filtering, league cards, league detail (metadata + active policies + submit form), division detail (commissioner description + leaderboard + rounds sidebar). The hierarchy is **Game → League → Division**.

## What changed (Leagues UX Restructure)

### Game filtering & new components (`ux-new-components`)
- **GameFilterBar**: Horizontal tab strip with colored dots (earthy tones assigned by sort order). "All" default. Hidden when only one game. `focus-visible` ring for WCAG compliance.
- **DivisionTabs**: Horizontal division tabs with `role="tablist"`, `role="tab"`, `aria-selected` for accessibility.

### League discovery & league detail (`ux-league-views`)
- **LeagueCard**: Fully clickable with keyboard support (Enter/Space). Left color bar in game color. Divisions as one-line serif entries. `color-mix()` hover states — 3% tint light, 7% dark. Inner buttons passthrough via `.closest()`.
- **LeaguesList**: Game grouping via GameFilterBar. Per-game color assignment.
- **LeagueDetail**: Two-column layout (metadata + standings left, submit form right). Active policies with edge-to-edge hover backgrounds (padding moved from section to row). Policy rows link to v1 pages. Player names in accent color → Player Profile.
- **GameDetail**: Mods-first layout, breadcrumbs.

### Division detail (`ux-division-detail`)
- **Commissioner description**: Dynamic rows from API `commissioner_description` data. No hardcoded labels — field names title-cased from keys. "Next Round" always first with fallback. 20px icons + body text at 70% opacity, hover to 100%. Floating tooltip (left, via floating-ui) shows field label.
- **Hide-failed toggle**: Serif italic muted text — "show failed" / "hide failed" toggles visibility of failed rounds. `aria-pressed` for accessibility.
- **Rounds sidebar**: Scrollable list with status dots and skeleton loading.

## Contributing PRs

| PR | What it adds |
|----|-------------|
| [#12422](https://github.com/Metta-AI/metta/pull/12422) `maxwell/leagues-index` | GameFilterBar, LeagueCard, LeaguesList, LeagueDetail, GameDetail, UnifiedLeaderboard |
| [#12423](https://github.com/Metta-AI/metta/pull/12423) `maxwell/league-division-index` | DivisionDetail with commissioner tooltips, hide-failed toggle, DivisionTabs |
| [#12426](https://github.com/Metta-AI/metta/pull/12426) `maxwell/leagues-polish` | Game colors, skeleton loading, edge-to-edge hover, style polish |

## API endpoints

| Endpoint | Used by |
|----------|---------|
| `GET /v2/games` | useV2ExplorerData (GameFilterBar filtering) |
| `GET /v2/leagues` | useV2ExplorerData (LeaguesList) |
| `GET /v2/divisions` | useV2ExplorerData (LeagueCard divisions) |
| `GET /v2/leagues/{id}/division-ladder` | useLeagueLadders (standings rail) |
| `GET /v2/league-policy-memberships` | useV2ExplorerData (active policies in LeagueDetail) |
| `GET /v2/rounds?division_id={id}` | DivisionDetail (rounds sidebar) |
| `POST /v2/league-submissions` | SubmitPolicyForm (submit to league) |
| `GET /v2/divisions/{id}/leaderboard` | useDivisionLeaderboard (DivisionDetail, LeagueCard) |

## Design stories

**Commissioner description** went through six iterations: 4-column grid → ruled rows → icons+labels+values → three-column spread → right-aligned labels → final: labels hidden, icons + body visible, tooltip on hover. Preserves scanning while keeping context accessible on demand.

**Hide-failed toggle** evolved from native checkbox → dotted-underline serif button → serif italic muted text. The simplest approach won — understated text that doesn't compete with the rounds list.
