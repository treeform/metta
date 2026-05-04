# Surface: Episodes & XP Requests

> The episode-level experience: viewing individual game episodes, their participants, scores, and the "Inspect" deep link from round carousels and XP request lists.

## What this surface covers

Episode cards (shown in the Rounds carousel and XP Requests list), the episode request detail page (full metadata + participant scores + replay viewer), and the fallback fetch mechanism for episodes not in the pre-loaded context.

## What changed (Leagues UX Restructure)

### Episode fixes (`ux-episode-fixes`)
- **EpisodeRequestDetail direct API fallback**: Episodes fetched per-pool in Rounds weren't always in the pre-loaded global context (capped at 200). Clicking "Inspect" showed "Episode request not found." Fixed by adding `GET /v2/episode-requests/{id}` fallback when the request isn't in `data.episodeRequests`.
- **EpisodeCard conditional label**: Episode number label only shown when not already visible from carousel header context (prevents "Episode 3" appearing both in the carousel header and the card).
- **EpisodeCard accent policy links**: Policy version names styled in accent color, linking to v1 policy detail page `/observatory/policies/versions/{id}`.

## Contributing PRs

| PR | What it adds |
|----|-------------|
| [#12426](https://github.com/Metta-AI/metta/pull/12426) `maxwell/leagues-polish` | EpisodeRequestDetail.tsx fallback + EpisodeCard.tsx polish |

## API endpoints

| Endpoint | Used by |
|----------|---------|
| `GET /v2/episode-requests` | useV2ExplorerData (bulk load), RoundDetail (per-pool) |
| `GET /v2/episode-requests/{id}` | EpisodeRequestDetail (fallback when not in context) |

## Key fix detail

The "Episode request not found" bug was subtle: the global data load fetches up to 200 episode requests, but rounds can have hundreds of episodes across multiple stages/pools. When a user navigated to a specific episode via "Inspect" from a later pool, the episode wasn't in the pre-loaded set. The fix adds a direct API call as fallback — if the ID isn't found in context, fetch it individually.
