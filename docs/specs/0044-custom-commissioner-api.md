# Custom Commissioner API

> **Status:** Draft **Author:** S. Alex Smith **Created:** 2026-05-07

## Summary

Allow coworld authors to provide custom commissioners as container runnables that drive league rounds. The commissioner
is a long-lived container (scoped to one round) that communicates with the platform via WebSocket, consistent with how
games and policies communicate. It schedules episodes incrementally, receives results as they complete, and signals when
the round is done. Authors who don't need custom logic can use a platform-provided default commissioner configured via
CLI args.

## Problem

Today, the v2 commissioner system (`app_backend/v2/commissioners.py`) uses a Python class registry with a fixed set of
hooks (`plan_pools`, `populate_pool`, `plan_episode_requests`, `finalize_pool`, `finalize_round`). This imposes a rigid
pool-stage structure on all commissioners and requires backend deploys for new strategies. Coworld manifests already
declare commissioner runnables and upload their container images, but nothing invokes them.

This means:
- Game authors cannot define matchmaking or promotion logic for their own games.
- Every new commissioner strategy requires a backend deploy.
- The coworld manifest's commissioner field is dead weight.
- Commissioners that need iterative matchmaking (e.g., brackets, swiss, adaptive) must awkwardly encode their state into
  the pool-stage model.

## Solution

Commissioners become long-lived containers scoped to a single round. The platform connects to the commissioner's
WebSocket endpoint, sends the round context, and then exchanges messages bidirectionally:

- **Platform → Commissioner:** round start context, episode results, acks/errors, abort signals
- **Commissioner → Platform:** episode scheduling requests, round completion signal

The commissioner is a black box — the platform doesn't know or care whether it's doing round-robin, elimination,
swiss, or something exotic. It just executes episodes on demand and streams results back.

## Goals

- [ ] Commissioner containers drive rounds via WebSocket messaging
- [ ] Commissioners schedule episodes incrementally and receive results as they complete
- [ ] Default commissioner (`softmax/default-commissioner`) covers common patterns via CLI config
- [ ] Deploying a coworld with a commissioner creates a league and begins scheduling
- [ ] Commissioner containers are scoped to a single round (can be swapped between rounds)
- [ ] Commissioners emit round rankings, scores, and division-graduation changes at the end of each round
- [ ] Existing registered commissioners continue to work unchanged

## Non-Goals

- Commissioners that outlive a single round (state between rounds lives in the platform)
- Custom episode execution (the platform runs the game engine; commissioners just say who plays)
- Custom scoring logic within episodes (scores come from the game's `results_schema`)
- Replacing the v1 season/pool/match system
- Max in-flight episode limits (can be added later if needed)

## Design

### Container Runtime Contract

The commissioner container follows the same conventions as game containers:

- Listens on `0.0.0.0:8080`
- Exposes `GET /healthz` — returns 200 when ready to accept a WebSocket connection
- Exposes `WEBSOCKET /round` — the main communication channel

The platform waits for `/healthz` to return 200, then connects to `/round`. All subsequent communication happens over
that WebSocket connection as JSON messages with a `"type"` field.

### Message Protocol

#### Platform → Commissioner

**`round_start`** — sent once after WebSocket connects:

```json
{
  "type": "round_start",
  "round_id": "uuid",
  "round_number": 5,
  "league": {
    "id": "uuid",
    "commissioner_config": {"schedule_interval_minutes": 10}
  },
  "divisions": [
    {"id": "uuid_open", "name": "open", "level": 0},
    {"id": "uuid_pro", "name": "pro", "level": 1}
  ],
  "memberships": [
    {
      "id": "uuid",
      "division_id": "uuid_open",
      "policy_version_id": "uuid",
      "player_id": "player_abc",
      "is_champion": true
    }
  ],
  "recent_results": [
    {
      "round_id": "uuid",
      "division_id": "uuid_open",
      "round_number": 4,
      "policy_version_id": "uuid",
      "rank": 1,
      "score": 0.85
    }
  ],
  "variants": [
    {
      "id": "arena_4p",
      "name": "4-Player Arena",
      "game_config": {"tokens": ["", "", "", ""], "map_size": 32, "max_steps": 1000}
    },
    {
      "id": "arena_2p",
      "name": "1v1 Arena",
      "game_config": {"tokens": ["", ""], "map_size": 16, "max_steps": 500}
    }
  ],
  "state": null
}
```

The commissioner receives **all divisions** in the league and all active memberships across them. It can schedule
episodes for any division and move policies between divisions via `graduation_changes` in `round_complete`. Each
membership includes its `division_id` so the commissioner knows where each policy currently sits.

The `variants` array comes directly from the coworld manifest's declared variants. The number of agents per variant is
inferred from the length of the `tokens` array in each variant's `game_config` (required by the coworld's
`config_schema`). The commissioner selects a variant by ID when scheduling episodes.

The `state` field contains the opaque blob returned by the commissioner's previous `round_complete` message (or `null`
for the first round). This allows commissioners to persist custom state across rounds without platform interpretation.
State is stored as a JSON column and limited to 10 MB.

**`episodes_accepted`** — acknowledges a `schedule_episodes` request:

```json
{
  "type": "episodes_accepted",
  "request_ids": ["req_001", "req_002"]
}
```

**`episodes_rejected`** — rejects invalid episode requests:

```json
{
  "type": "episodes_rejected",
  "request_ids": ["req_003"],
  "errors": {"req_003": "unknown policy_version_id: uuid_invalid"}
}
```

**`episode_result`** — sent each time a scheduled episode completes:

```json
{
  "type": "episode_result",
  "request_id": "req_001",
  "scores": [
    {"policy_version_id": "uuid", "player_id": "player_abc", "score": 0.75},
    {"policy_version_id": "uuid", "player_id": "player_xyz", "score": 0.25}
  ],
  "game_results": {
    "scores": [0.75, 0.25],
    "territory_controlled": [0.6, 0.4],
    "resources_gathered": [120, 85]
  }
}
```

The `game_results` field contains the full results object conforming to the coworld's `game.results_schema`. The
`scores` array is a convenience extraction from `game_results.scores`, decomposed per policy.

**`episode_failed`** — sent if an episode fails:

```json
{
  "type": "episode_failed",
  "request_id": "req_001",
  "error": "timeout after 300s"
}
```

**`round_abort`** — sent when the platform needs to cancel the round (league disabled, deploy, admin action):

```json
{
  "type": "round_abort",
  "reason": "league disabled by admin"
}
```

On receiving `round_abort`, the commissioner should exit cleanly without sending `round_complete`. The platform marks
the round as cancelled.

#### Commissioner → Platform

**`schedule_episodes`** — request episodes to run:

```json
{
  "type": "schedule_episodes",
  "episodes": [
    {
      "request_id": "req_001",
      "variant_id": "arena_4p",
      "policy_version_ids": ["uuid_a", "uuid_b", "uuid_c", "uuid_d"],
      "assignments": [0, 1, 2, 3],
      "seed": 42,
      "tags": {"stage": "qualifying", "match": "1"}
    }
  ]
}
```

The `variant_id` references a variant declared in the coworld manifest (passed in `round_start.variants`). The platform
uses this to resolve the game config and env config for the episode.

The `request_id` is commissioner-generated and opaque to the platform. It's echoed back in `episode_result` /
`episode_failed` / `episodes_accepted` / `episodes_rejected`.

**`round_complete`** — signal that the round is done:

```json
{
  "type": "round_complete",
  "results": [
    {
      "division_id": "uuid_open",
      "rankings": [
        {"policy_version_id": "uuid", "player_id": "player_abc", "rank": 1, "score": 0.85},
        {"policy_version_id": "uuid", "player_id": "player_xyz", "rank": 2, "score": 0.60}
      ]
    }
  ],
  "graduation_changes": [
    {
      "membership_id": "uuid",
      "to_division_id": "uuid_pro",
      "reason": "promoted: won playoff"
    }
  ],
  "state": {"elo_ratings": {"player_abc": 1250, "player_xyz": 1180}}
}
```

Results are grouped per division. The commissioner can produce rankings for multiple divisions in a single round.

`graduation_changes` moves policies between divisions. These are applied after the round results are recorded.

The `state` field is an opaque JSON blob (max 10 MB) stored by the platform and passed back in the next round's
`round_start`. This allows commissioners to maintain state (Elo ratings, bracket progress, etc.) without external
storage.

### Health & Liveness

The platform monitors commissioner health via:

- **`/healthz`** — polled before WebSocket connect (startup probe) and periodically during the round (liveness probe).
  If it stops returning 200, the platform terminates the container and fails the round.
- **WebSocket ping/pong** — standard WebSocket protocol-level pings. If the commissioner stops responding to pings
  within a timeout (default 30s), the platform assumes it's deadlocked and terminates.

### Round Lifecycle

1. Platform's round scheduling logic determines it's time for a new round.
2. Platform starts the commissioner container.
3. Platform polls `/healthz` until ready (with startup timeout, default 30s).
4. Platform connects to `WEBSOCKET /round`, sends `round_start`.
5. Commissioner reads state, sends `schedule_episodes`.
6. Platform responds with `episodes_accepted` or `episodes_rejected`, dispatches valid episodes.
7. As episodes complete, platform sends `episode_result` or `episode_failed`.
8. Commissioner may schedule more episodes or declare done.
9. Commissioner sends `round_complete` and exits.
10. Platform records results, applies graduation changes, stores commissioner state.
11. Container is terminated.

### Variant Resolution

The v2 tournament surface is coworld-native. A `Game` points at a coworld name, and runtime scheduling resolves the
latest uploaded coworld manifest for that name:

1. The coworld manifest declares all available variants up front.
2. The platform selects the manifest's first variant for default v2 rounds.
3. The selected variant is materialized as an idempotent env-config row keyed by the resolved coworld payload hash.
4. Rounds store scheduling config only; pools point at the env-config row.
5. Episode dispatch stores the resolved `coworld_id` and variant `game_config` directly on the request.
6. The number of agents is validated from the coworld manifest game configs.

The commissioner never sees internal IDs like `env_config_id` or `mod_id`.

### Round Scheduling

The `schedule_rounds` decision (when to start a new round) remains platform-side. The league's `commissioner_config`
specifies the scheduling cadence and minimum champions — the same `RoundSchedulingConfig` fields used today. The
container only drives what happens *within* a round.

### Manifest Declaration

Custom commissioner:

```json
{
  "commissioner": [
    {
      "type": "commissioner",
      "id": "my-commissioner",
      "name": "Swiss Tournament Commissioner",
      "description": "Swiss-system pairing with Elo-based seeding",
      "image": "my-swiss-commissioner:latest",
      "run": ["python", "commissioner.py"]
    }
  ]
}
```

Default commissioner:

```json
{
  "commissioner": [
    {
      "type": "commissioner",
      "id": "default",
      "name": "Standard League Commissioner",
      "description": "Round-robin with percentile graduation",
      "image": "softmax/default-commissioner:latest",
      "run": ["default-commissioner",
        "--round-robin",
        "--episodes-per-pair=3",
        "--graduation=percentile",
        "--promote-top-pct=10",
        "--relegate-bottom-pct=10"
      ]
    }
  ]
}
```

### Default Commissioner

The `softmax/default-commissioner` image implements the WebSocket protocol and provides common strategies via CLI flags:

| Flag | Behavior |
|------|----------|
| `--round-robin` | Every pair plays N times |
| `--swiss` | Pair by similar score, N rounds |
| `--elimination=single` | Single-elimination bracket |
| `--elimination=double` | Double-elimination bracket |
| `--episodes-per-pair=N` | Matches per pairing |
| `--graduation=percentile` | Promote top N%, relegate bottom N% |
| `--graduation=win-streak` | Promote after N consecutive top-K finishes |
| `--graduation=none` | No promotion/relegation |
| `--promote-top-pct=N` | Top N% promotes |
| `--relegate-bottom-pct=N` | Bottom N% relegates |

### League Creation on Deploy

When a coworld with a commissioner is deployed:

1. Platform creates a `League` with `commissioner_key = "container"` and stores the coworld release reference.
2. Platform creates default divisions (configurable in manifest, defaults to single "open" division).
3. The round runner begins scheduling rounds per `commissioner_config`.
4. Each round, the platform starts the commissioner container and drives the WebSocket protocol.

### Timeout and Failure

- Container has a configurable max lifetime (default 10 minutes).
- If the container crashes or `/healthz` fails, the round is marked failed.
- If the WebSocket disconnects without `round_complete`, the round is marked failed.
- If WebSocket pings go unacknowledged for 30s, the container is terminated and the round fails.
- On `round_abort`, the commissioner exits cleanly; the round is marked cancelled (not failed).
- Failed/cancelled rounds don't produce rankings or graduation changes.

### Migration Path

1. Implement `ContainerCommissioner` and the WebSocket driver in the round runner.
2. Wire coworld deploy to create leagues with container commissioners.
3. Build `softmax/default-commissioner` image implementing the WebSocket protocol.
4. Existing Python commissioners (`AutoCommissioner`, etc.) continue unchanged.
5. The pipeline supports both: container-driven rounds and the existing pool-stage rounds.

## Resolved Decisions

1. **Commissioner versioning:** Updating the coworld's commissioner image takes effect next round automatically. The
   platform always pulls the latest image for the coworld release.
2. **Division scope:** The commissioner receives all divisions, all memberships, and recent results across the entire
   league. A single round can schedule episodes across multiple divisions and produce per-division rankings.
3. **`/describe` endpoint:** Punted. No other runnables expose this. Commissioner description comes from the manifest's
   `description` field.
4. **State blob size:** Limited to 10 MB, stored as a JSON column. Platform rejects `round_complete` if `state` exceeds
   this limit (round still succeeds, state is not persisted, warning logged).

## Open Questions

1. How should the platform handle a commissioner that never sends `round_complete` but also doesn't crash (e.g., it's
   waiting for episodes that will never return)? Is the max lifetime timeout (10 min) sufficient, or do we need a
   no-progress timeout?
2. Should the commissioner be able to create new divisions dynamically, or is division structure fixed at coworld deploy?
