# Surface: You & Player Profile

> The player's home base and identity pages — "What's happening with me?" and "Who is this player?"

## What this surface covers

The You tab (default landing), player detail pages, and the supporting infrastructure for player-centric views: mod detail breadcrumbs, pool detail skeletons, and the round components used in inline round views.

## What changed (Leagues UX Restructure)

### Remaining detail pages (`ux-remaining-details`)
- **PlayerDetail**: Compact inline counts in the subtitle — "5 policies", "3 submissions", "2 active placements" — as 13px italic text in a flow layout. All policy names link to v1 detail pages. Breadcrumbs: You → {Player Name}.
- **ModDetail**: Breadcrumbs updated to Leagues → {Game} → {Mod}.
- **PoolDetail**: Added skeleton loader for loading state. Breadcrumbs updated.
- **V2ExplorerRoundComponents**: `filteredDivisions` wrapped in `useMemo` to prevent re-render loop (was creating new array reference every render as a plain const used in useEffect deps). Added `let cancelled = false` cleanup to RoundDetailInline.

## Contributing PRs

| PR | What it adds |
|----|-------------|
| [#12426](https://github.com/Metta-AI/metta/pull/12426) `maxwell/leagues-polish` | PlayerDetail stats + breadcrumbs, ModDetail breadcrumbs, PoolDetail skeleton, V2ExplorerRoundComponents fixes |

## API endpoints

| Endpoint | Used by |
|----------|---------|
| `GET /players` | useMyOverview (player list) |
| `POST /players` | PlayerSelector, YouTab (onboarding) |
| `POST /players/{id}/default` | PlayerSelector (set default) |
| `GET /v2/league-policy-memberships` | PlayerDetail (active placements) |
| `GET /v2/league-submissions` | PlayerDetail (submissions table) |
| `GET /v2/policy-versions?mine=true` | useMyOverview (user's policies) |

## Design principles

- **Compact inline stats**: Stats are 13px italic counts in a flow layout beneath the player name — not big numbers. Understated, like a byline.
- **"You" is the root**: Breadcrumbs on player pages start with "You", establishing the player identity as the anchor of personal navigation.
