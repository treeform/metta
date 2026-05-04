# Surface: Rounds

> The richest single view in the Observatory — standings, an episode carousel, and stage navigation combined into one two-column layout.

## What this surface covers

Everything a user sees when clicking into a specific round: standings with two-line rows (player + policy), the episode carousel with arrow navigation, inline stage tabs, "Your Performance" section, and the full breadcrumb hierarchy down to the round level.

## What changed (Leagues UX Restructure)

### RoundDetail rewrite (`ux-round-detail`)
- **Two-column layout**: 1/3 standings + 2/3 episodes, gap-12 (48px)
- **Two-line standings rows**: Player name on line 1, policy version underneath on line 2. Rank at 18px serif semibold. Scores as whole numbers via `Math.round()` (Your Performance retains full precision with `.toFixed(4)`).
- **Episode carousel**: One episode at a time with arrow navigation. Chronological order, starts at most recent. Header shows "Episode {N} / {total}".
- **Stage tabs inline**: In the episodes header row, next to carousel arrows. Active stage gets terracotta underline. Tabs show even for single-stage rounds.
- **Status chip inline with h1**: Compact header instead of separate status row.
- **Medal colors**: Gold/silver/terracotta for top 3 in standings.
- **Default to latest stage**: Last pool selected on initial load.
- **useEffect cleanup**: Added `let cancelled = false` pattern to prevent state updates after unmount.
- **League lookup fix**: Changed from `.name` to `.id` comparison (correctness fix).
- **Removed dead `hasStages` variable**.

## Contributing PRs

| PR | What it adds |
|----|-------------|
| [#12424](https://github.com/Metta-AI/metta/pull/12424) `maxwell/division-round-index` | Complete RoundDetail.tsx rewrite |
| [#12426](https://github.com/Metta-AI/metta/pull/12426) `maxwell/leagues-polish` | Stage tabs timeline, Your Performance, carousel start-at-recent, style polish |

## API endpoints

| Endpoint | Used by |
|----------|---------|
| `GET /v2/rounds/{round_id}` | RoundDetail (full round detail including pools and results) |
| `GET /v2/pools/{pool_id}` | RoundDetail (per-pool lazy load for episode data) |
| `GET /v2/episode-requests?pool_id={id}` | RoundDetail (episodes per stage/pool) |

## Design stories

**Two-line standings** was a breakthrough after four failed attempts to align policy names in a separate column: inline after name (misaligned), fixed-width column (broke on narrow), CSS grid fractional widths (drifted), `minmax(0, auto)` (collapsed). Putting policy under the name solved everything: clear hierarchy, natural alignment, responsive.

**Episode carousel** evolved through: full scrollable list (overwhelming) → two-column all-episodes (noisy) → one-at-a-time carousel (clean). Then: fixed click-bubbling with `e.stopPropagation()`, deduplicated "Episode N" label, reversed to chronological starting at end.

**Stage tabs** started as a separate full-width "Stages" section with header and completion counter. Merging into the episodes header made them compact and contextual. "Timeline fill" effect (all tabs up to selected highlighted) was changed to active-only for clarity.
