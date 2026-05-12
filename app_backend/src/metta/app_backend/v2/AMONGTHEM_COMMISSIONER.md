# AmongThem Commissioner

The AmongThem commissioner is a protocol-shaped v2 commissioner. It implements the same
`schedule_episodes` / `complete_round` contract that the future WebSocket-driven container
runtime will speak, so the in-process implementation can be lifted into a container later
without changing its observable behavior.

The shared protocol models live in `packages/coworld/src/coworld/commissioner/protocol.py`.

The game-specific assumptions here follow the current BitWorld Among Them package:
`https://github.com/Metta-AI/bitworld/tree/master/among_them`.

## Goals

- Run enough matches for AmongThem results to be less noisy than a single episode round.
- Rotate policies through player slots so seat effects are visible and balanced.
- Score policies by role-balanced win rate rather than raw average reward.
- Emit API-visible role win-rate and role-exposure tables through `Round.round_display`.
- Keep the implementation close to the future container commissioner protocol.

## Non-goals

- This does not implement the generic commissioner WebSocket driver.
- This does not create new Coworld variants or mutate uploaded game configs to add fixed role slots.
- This does not add UI table rendering. Tables are available in `round_display` for API consumers.

## Code

The commissioner lives in `app_backend/src/metta/app_backend/v2/commissioners.py` as
`AmongThemCommissioner`. It is registered under `commissioner_key="among_them"` and is the
implementation backing the seeded Among Them Daily league.

The class overrides three hooks on the v2 `Commissioner` base:

- `schedule_episodes` returns `coworld.commissioner.protocol.ScheduleEpisodes` directly.
- `complete_round` returns `coworld.commissioner.protocol.RoundComplete` directly.
- `describe_division` adds the Among Them leaderboard and scoring-mechanics copy.

The remaining v2-specific hooks (`schedule_rounds`, `on_round_completed`, `finalize_pool`)
come from `RandomSchedulingMixin` / `NoOpRoundCompletedMixin` / the base default.

## Protocol Shape

The future container runtime exchanges these high-level messages:

- `RoundStart`: round, league, division, membership, recent result, variant, and state context.
- `ScheduleEpisodes`: episode requests produced by the commissioner.
- `EpisodeResult`: completed episode scores and optional raw Coworld `game_results` sent back by the platform.
- `RoundComplete`: final rankings, graduation changes, optional state, and optional display metadata.

The pipeline owns the v2 ↔ protocol translation in one place
(`app_backend/src/metta/app_backend/v2/pipeline.py`):

```text
v2 pipeline
  -> commissioner.schedule_episodes(pool, entries, num_agents) -> ScheduleEpisodes
  -> pipeline writes EpisodeRequest / EpisodeRequestPolicy rows
  -> Coworld dispatch executes the episodes
  -> pipeline collects EpisodeResult and calls commissioner.complete_round(...)
  -> commissioner.complete_round(round_row, pools, all_pool_entries) -> RoundComplete
  -> pipeline writes RoundResult rows and round_display
```

Protocol `EpisodeRequest.policy_version_ids` is the ordered per-slot policy list. Repeated
policy version IDs are valid when one policy should control multiple slots. The pipeline maps
that ordered list back into v2 `EpisodeRequest.assignments` (indices into the pool entry list)
when writing rows.

## BitWorld Rules

The BitWorld Among Them package defines the tournament shape the commissioner is trying to preserve:

- The current default tournament episode has eight player slots with two imposters.
- Game config can define fixed `slots` by index with role and color, while the runner injects `tokens`.
- Observatory infers player count from the manifest's fixed `game.config_schema.properties.tokens` length. Variant
  `game_config` must not include runner-managed `tokens`.
- The game writes JSON results with one value per player slot, including `scores`, `win`, `crew`, `imposter`, `tasks`,
  `kills`, and vote counters.
- Draws are represented by `win=false` for every slot, even though raw task or kill rewards may be non-zero.

The commissioner therefore treats player-slot order as meaningful. Scheduling rotates policies through slots; scoring
uses the authoritative result role and win fields when completed Coworld jobs are converted into `EpisodeResult`.

## Scheduling

AmongThem Daily is seeded with:

- `commissioner_key="among_them"`
- `minimum_champions=<manifest token count>`
- `schedule_interval_minutes=10`
- `default_execution_backend="dispatch"`
- one `Role-balanced round` stage with `num_episodes=32` and `min_episodes_per_entrant=32`

The seeded `minimum_champions` value comes from `validate_coworld_manifest_game_configs`, which requires equal
`minItems` and `maxItems` for the `tokens` array in the Coworld game config schema. The same inferred count is stored as
the Coworld env config's `num_agents` and passed to episode scheduling.

Each episode uses one policy per player slot. For an N-player variant and N entrants, `32` episodes means each policy
appears in each player slot roughly `32 / N` times. With the current eight-player BitWorld default, if the uploaded
variant fixes six crew slots and two imposter slots, that gives each entrant 24 observed crew games and 8 observed
imposter games. For larger pools, the episode window advances by one entrant at a time around the pool, which preserves
seat rotation instead of repeatedly scheduling the same fixed groups.

The episode count is:

```text
max(num_episodes, ceil(num_entries * min_episodes_per_entrant / num_agents))
```

## Scoring

AmongThem scores from the BitWorld result arrays preserved in `EpisodeResult.game_results`.

For each completed episode, each player-slot result supplies:

- `crew` / `imposter`: the actual role assigned by the game.
- `win`: whether that slot won the game.
- `scores`: the raw task/kill/win reward, kept for metadata but not used as the ranking score.

Draws count as role appearances with no role win.

For each policy, the commissioner tracks:

- crew games
- crew wins
- crew observed win rate
- imposter games
- imposter wins
- imposter observed win rate
- total appearances

The ranking score is the role-balanced legacy score:

```text
crew_score = (crew_wins + 1) / (crew_games + 2) * 100
imposter_score = (imposter_wins + 1) / (imposter_games + 2) * 100
score = crew_score + imposter_score
```

The Laplace prior keeps policies with sparse role exposure from receiving extreme scores.

## Display Metadata

`finalize_round` writes normal `RoundResult` rows so existing leaderboards continue to work.

It also writes `round_display` with the usual `phases` plus two tables:

- `role_win_rates`: rank, policy, player, score, crew win rate, imposter win rate, appearances.
- `role_exposure`: rank, policy, crew games/wins, imposter games/wins.

Each `RoundResult.result_metadata` also stores the role stats for that policy.

## Migration Path

When the generic container commissioner runtime lands, the target shape is:

- Keep `coworld.commissioner.protocol` as the shared contract.
- Move `AmongThemCommissioner` logic behind a commissioner container `/round` WebSocket handler.
- Swap the in-process commissioner for the container runtime in the pipeline; commissioner
  callers do not need to change.
- Preserve the same `ScheduleEpisodes` and `RoundComplete` payload shape so tests and result
  semantics stay stable.
