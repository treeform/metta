# Coworld Mechanics

This document covers Observatory's private Coworld mechanics. The public user-facing contract lives under
`packages/coworld/src/coworld/`; backend operators should treat that package as the external SDK surface.

For runner details, see `packages/coworld/src/coworld/runner/KUBERNETES_RUNNER_README.md`.

## Public surface

Users see the `coworld` package:

- Coworld authors build a package with `coworld_manifest.json`, local docs, variants, and runnable Docker images.
- Authors run `uv run coworld certify ...` to smoke test the package locally.
- Authors run `uv run coworld upload-coworld ...` to publish the manifest and runnable images to Observatory.
- Policy developers can run `uv run coworld play <local-manifest-or-public-uri-or-coworld-id>` to play a Coworld
  locally, and `uv run coworld download <coworld-id>` to materialize the public manifest and image references for local
  development.
- Operators and authors can inspect uploaded Coworlds and images with `uv run coworld list`,
  `uv run coworld show <coworld-id>`, and `uv run coworld images [image-id]`.
- Policy developers can inspect v2 tournament results and fetch their episode artifacts with commands such as
  `uv run coworld results div_...`, `uv run coworld episode-stats ereq_...`, and
  `uv run coworld replays --division div_... --mine --download-dir replays/`.
- Authenticated users can host uploaded Coworlds from the CLI with `uv run coworld hosted-game create <coworld-id>` and
  claim a player slot with `uv run coworld hosted-game join <play-session-id>`.

The public package should not know Observatory's private ECR layout, cross-account roles, or database internals. Its
tournament commands go through the HTTP v2 league, round, pool, episode, and job artifact APIs.

## Coworld upload

Coworld upload keeps image identity separate from registry location:

- The stored Coworld manifest references Softmax-managed images by `container_image_id`.
- Observatory jobs resolve those IDs to private pull-registry digest URIs.
- The public digest URI is written to the container image row after Observatory mirrors the image into ECR Public.

`upload-coworld` only pushes to the private upload destination returned by `/v2/container_images/upload`. It rewrites
the submitted manifest to `container_image_id` references, then posts that standalone manifest to `/v2/coworlds/upload`.
The upload route validates that every referenced `container_image_id` belongs to the submitting user and is ready before
storing the manifest. Protocol documentation fields remain explicit `type: "uri"` or `type: "text"` document objects in
the stored manifest; Observatory does not inline protocol documentation content during upload.

The public mirror is backend-owned but not inline with upload completion. `/v2/container_images/upload/complete` records
the private ECR digest and marks the image ready. A singleton `coworld-image-publisher` deployment scans ready container
images referenced by stored Coworld manifests and missing `public_image_uri`, copies their manifest blobs into
`ARTIFACTS_ECR_PUBLIC_REPOSITORY` in ECR Public, and records `ContainerImage.public_image_uri`. Policy upload images are
not mirrored merely because they use the same container image upload flow. The mirrored manifest is tagged with the
Softmax `container_image_id`; this keeps ECR Public serving the image through the registry API while the stored public
URI remains digest-pinned. Failed copies leave the row unpublished so the worker retries later. Container image API
responses report `published` only for Coworld-referenced images once `public_image_uri` is present; internally the
stored `ready` status remains the runtime pull-eligibility state.

Stored manifests are never passed directly across runtime or public boundaries. `coworld/manifest_images.py` is the
single resolver for Softmax-managed manifest image references:

- `target="public"` replaces `container_image_id` values with recorded public digest URIs. `GET /v2/coworlds/{id}` uses
  this mode; if a referenced Softmax image has not been mirrored yet, the endpoint returns `409` instead of exposing a
  private ECR URI.
- `target="runner"` replaces `container_image_id` values with private pull-registry digest URIs and ensures ECR pull
  permissions for those repositories. Coworld episode jobs and hosted replay jobs both use this mode.
- External image references pass through in both modes.

CLI commands that accept a manifest URI also accept a bare `cow_...` ID and resolve it through `GET /v2/coworlds/{id}`
using the configured Observatory server.

ECR private repositories cannot be made public in place. ECR Public is a separate registry, so Observatory must mirror
images into it before anonymous clients can pull them.

## Policy upload

Coworld policies are Docker image policies:

1. The client calls `/v2/container_images/upload` and receives scoped private ECR push credentials.
2. The client pushes the local Docker image to the returned repository and tag.
3. The client calls `/v2/container_images/upload/complete`; Observatory records the private ECR digest and keeps the
   policy image private to Observatory runtime pullers.
4. The client calls `/stats/policies/docker-img/complete`; Observatory creates a `PolicyVersion` whose artifact source
   is `container_image_id`. The same request may include `policy_secret_env`, populated by
   `uv run coworld upload-policy --secret-env KEY=VALUE` and `--use-bedrock`.

Policy attributes may include Coworld runtime metadata such as `run` and `env`. Job hydration reads those attributes and
turns the policy version into a player runnable for the episode.

Policy secrets use the same storage and dispatch contract as classic Cogames policy uploads:

1. `/stats/policies/docker-img/complete` validates `policy_secret_env`, pre-generates the `PolicyVersion` UUID, and
   writes the secret dict to AWS Secrets Manager as `cogames/policy-secrets/<policy-version-id>`.
2. Coworld job dispatch receives the ordered `JobPolicyVersion` rows, fetches any matching Secrets Manager entries, and
   writes a short-lived encrypted bundle to `POLICY_SECRETS_BUCKET` at `job-secrets/<job-id>/bundle.json`.
3. The dispatcher passes only a presigned `POLICY_SECRETS_URI` to the Coworld coordinator worker. The game container and
   `coworld-init-config` do not receive that URI.
4. `coworld.runner.kubernetes_runner` reads the bundle, merges each slot's secret env over the public player runnable
   env, and injects the result into that slot's child player pod. A player pod receives only the secrets for its own
   policy position. Slots with `USE_BEDROCK=true` run under the `episode-runner` service account so the tournament
   Bedrock IRSA role is available to that player pod.
5. The normal job event processor cleanup deletes the per-job S3 bundle after the job reaches a terminal state.

## League wiring

Coworlds become v2 games through seed data:

- `v2/seed.py` loads uploaded Coworld rows, validates the manifest config contracts, and derives player count.
- Player count is inferred from the fixed `tokens` array length declared in `game.config_schema`. Variant
  `game_config` values omit `tokens`; the runner injects generated tokens at execution time.
- Each Coworld name maps to at most one v2 game; leagues hang off that game.
- Runtime materializes the latest Coworld's first manifest variant into an idempotent v2 env config containing
  `coworld_id` and concrete `game_config`.

From this point on, commissioners and pipeline code mostly operate on v2 abstractions: policy versions, pools, rounds,
env configs, episode requests, and round results.

## Match execution

Coworld match execution starts when v2 pipeline code creates episode requests for a round:

1. A commissioner schedules a round by selecting ordered per-slot policy version entries.
2. The pipeline resolves the league game's Coworld name to the latest upload and first manifest variant.
3. The pipeline expands the round into episode requests, storing `coworld_id` and `game_config` inline on each request.
4. `v2/episode_requests.py` emits `JobType.coworld_episode` jobs with `coworld_id`, `game_config`, and the ordered
   policy version IDs for the player slots.
5. `routes/coworld_job_payloads.py` hydrates that logical job into the runtime payload:
   - loads the stored Coworld manifest,
   - resolves each policy version to a ready `ContainerImage`,
   - ensures runtime ECR pull permissions for Coworld and policy repositories,
   - rewrites private push-registry refs to the configured pull registry when needed,
   - builds the `CoworldEpisodeJobSpec` consumed by the runner.
6. `job_routes.py` stores `JobPolicyVersion` rows so later result processing can map player positions back to policy
   versions.

## Kubernetes runner

The backend dispatches Coworld jobs to the eval cluster as ordinary Kubernetes Jobs. The parent job contains:

- `coworld-init-config`, which writes the concrete game config and generated player tokens.
- `game`, a regular non-restarting container that runs `manifest.game.runnable`.
- `worker`, the coordinator entrypoint from `coworld.runner.kubernetes_runner`.

The coordinator creates one child pod per player runnable. Player pods receive only their slot token, slot index, and
the game websocket URL. The game writes results and replay artifacts to the paths/URIs supplied by the runner. The
game container is not restarted. If the coordinator fails before the episode completes, it writes runner error info,
deletes child player pods, then deletes the parent Kubernetes Job so Kubernetes terminates the game container without
sharing the worker process namespace with the user-supplied game image.

See `packages/coworld/src/coworld/runner/KUBERNETES_RUNNER_README.md` for pod shape, environment variables, artifact
URIs, RBAC, and cleanup behavior.

## Result processing

The job event processor treats Coworld jobs as JSON-result jobs:

- On pod success, it reads `JobArtifact.RESULTS` from S3 as JSON.
- It copies the replay to the public replay location with `game_engine="coworld"`.
- It calls `finalize_successful_coworld_episode_job`, which records the job result, Coworld scores, replay URI, and
  runtime metadata.
- On missing or invalid results, it marks the job failed with `result_missing` or `result_error`.
- On pod failure, it captures logs and records runner-identified failed policy metadata when available.

The v2 pipeline later converts completed Coworld job results into `EpisodeResult` objects, aggregates them into
`RoundResult` rows, and exposes standings through the normal v2 round and leaderboard APIs.

## Hosted play sessions

Hosted Coworld play is a lightweight lobby path for human casual play. It intentionally does not use the full Coworld
episode job runner shape and it does not create a public Ingress per game. The browser-facing URLs stay on the
Observatory API origin, and the API server proxies traffic to a private in-cluster Service.

The hosted play path is:

1. An authenticated user opens `/observatory/v2/coworld-play` and creates a game from any uploaded Coworld.
2. The frontend posts `{coworld_id, variant_id, allow_spectators}` to `/v2/coworlds/play/session`.
3. `routes/coworld_routes.py` loads the Coworld row, resolves the stored manifest with `target="runner"`, chooses the
   requested variant or first variant, derives the player count from the fixed length declared by
   `game.config_schema.properties.tokens`, generates player tokens, validates the final game config, and creates a
   `coworld_play_sessions` row. Variant `game_config` remains token-free; hosted play injects runner-managed tokens the
   same way certification and commissioner-backed Coworld runtime configs do.
4. `job_runner/coworld_play.py` creates a short-lived Kubernetes Job named from the generated `ps_...` play session ID.
   The Job contains only the game container from `manifest.game.runnable`. Hosted-play pods use
   `app=coworld-hosted-play` and do not carry a `job-id` label, so the episode job watcher and event processor do not
   treat them as `JobRequest` pods.
5. The play launcher writes the concrete game config, including generated tokens, into a ConfigMap mounted at
   `/coworld/config/config.json`. It mounts an empty output directory at `/coworld/out` and passes:
   - `COGAME_CONFIG_URI=file:///coworld/config/config.json`
   - `COGAME_RESULTS_URI=file:///coworld/out/results.json`
   - `COGAME_SAVE_REPLAY_URI=file:///coworld/out/replay.json`
6. The play launcher creates a private Service for the game container's HTTP port and stores the Service name in the
   play session row.
7. The create route returns app-relative lobby and join URLs:
   - `/observatory/v2/coworld-play/<play-session-id>`
   - `/observatory/v2/coworld-play/<play-session-id>/join`

The join flow is deliberately readiness-first:

1. A browser opens the public join URL and is redirected to the public claim route.
2. The claim route posts to `/v2/coworlds/play/session/<play-session-id>/join`.
3. The backend first waits for the Kubernetes Service to have an endpoint. If the game is still starting, the join
   request returns `503` and does not consume a player slot.
4. Once ready, the backend takes a Postgres advisory lock for the play session, assigns the next open slot, records the
   player claim, and returns a proxied player URL:
   `/v2/coworlds/play/session/<play-session-id>/proxy/clients/player?address=wss://.../proxy/player?slot=<n>&token=<token>`.
5. If the same authenticated user joins again, the backend returns the same claimed slot instead of consuming another
   slot.

Spectator URLs use the same client-address convention:
`/v2/coworlds/play/session/<play-session-id>/proxy/clients/global?address=wss://.../proxy/global`. The `address` query
param is consumed by the browser client and contains the full websocket URL to open through the API proxy. When
`address` is present, the client does not merge top-level page query params into the game websocket URL.

The proxy routes are:

- HTTP: `GET /v2/coworlds/play/session/<play-session-id>/proxy/<path>`
- WebSocket: `/v2/coworlds/play/session/<play-session-id>/proxy/<path>`

Allowed proxied paths are intentionally narrow:

- `healthz`
- `clients/player`
- `player`
- `clients/global` and `global` only when `allow_spectators=true`

The play Job includes a small proxy sidecar. The public backend encodes the requested game path and query into the
Kubernetes API Service proxy path, and the sidecar decodes it before forwarding to the game container on localhost. This
keeps player websocket query params such as `slot` and `token` intact even though the Kubernetes API websocket proxy does
not forward query strings. HTTP requests are forwarded with `httpx`; WebSocket requests are tunneled with
`websockets.connect`. Both paths wait for the Service endpoint before forwarding so browser requests do not surface the
Kubernetes API server's "no endpoints available" response.

Hosted play sessions are not scored league matches. The backend does not create `JobRequest` rows, `JobPolicyVersion`
rows, child player pods, or `Episode` rows for this path. The game container may write results and replay files inside
its pod, but the current hosted play session model does not upload or record them as Observatory episodes. This keeps
casual play isolated from tournament execution and avoids bringing policy runtime secrets, coordinator workers, and
result finalization into the lobby flow.

Session lifetime and routing are controlled by dispatcher config:

- `COWORLD_PLAY_SESSION_TTL_SECONDS` caps how long the play Job can run.
- `COWORLD_REPLAY_SESSION_READY_TIMEOUT_SECONDS` is reused as the Service readiness wait timeout.
- `STATS_SERVER_URI` defines the public API origin used for player and spectator proxy URLs.
- `JOB_NAMESPACE` selects the namespace for the play Job, ConfigMap, and Service.

The join, claim, session state, and proxy URLs are public because shared game links and browser WebSocket requests
cannot attach Observatory API auth headers. The unguessable `ps_...` play session ID plus per-slot token are the
temporary capabilities for access. Session creation and listing remain authenticated, but creation does not require
Coworld ownership; any authenticated user can host any uploaded Coworld. Termination is restricted to the user who
created the hosted play session.

Hosted play and hosted replay use the same exposure model: a short-lived Kubernetes workload plus a private Service,
with Observatory acting as the browser-facing HTTP/WebSocket proxy. The important difference is that hosted play starts
a fresh mutable game from a concrete config and generated tokens, while hosted replay starts a viewer from an existing
replay artifact.

## Hosted replay sessions

Hosted Coworld replay viewing is intentionally keyed by `(coworld_id, replay_uri)`, not by job ID. The `coworld_id`
selects the stored Coworld manifest, which supplies the game image, command, args, and environment. The `replay_uri`
selects the replay artifact to load. That makes the hosted viewer work for both Observatory-generated episode replays
and replay files that were produced outside the job system.

The hosted replay path is:

1. Episode details link to `/observatory/coworld-replays/<coworld-id>?replay_uri=<replay-uri>` when a Coworld episode
   has a replay URL.
2. `CoworldReplayFrame` posts `{coworld_id, replay_uri}` to `/v2/coworlds/replays/session`.
3. `routes/coworld_routes.py` loads the Coworld row, resolves the stored manifest with `target="runner"`, and calls
   `create_coworld_replay_session`.
4. `job_runner/dispatcher.py` ensures a warm Deployment replay pool exists for the Coworld and starts
   `manifest.game.runnable` with `COGAME_REPLAY_SERVER=1`.
5. The dispatcher waits for the pool Service to have endpoints and returns
   `<STATS_SERVER_URI>/v2/coworlds/replays/<coworld-id>/sessions/<session-id>/proxy/clients/replay?uri=<replay-uri>`.
6. The frontend embeds that returned URL in an iframe. The Observatory API server proxies both the initial HTTP page and
   the replay WebSocket to the replay pool Service. The game container loads the replay from the proxied `uri` query
   parameter when the replay websocket connects.

Replay sessions do not create the normal Coworld episode runner shape. There is no `coworld-init-config` container, no
coordinator worker, no player pods, no replay presigning, no per-session Kubernetes Job, and no per-session public DNS
record. Replay files carry the recorded episode data; the manifest is needed only to identify and run the game viewer
that understands that replay. The game container is responsible for loading the replay URI supplied on the replay route.

Session lifetime and routing are controlled by dispatcher config:

- `COWORLD_REPLAY_POOL_REPLICAS` controls how many warm replay worker pods exist per Coworld.
- `COWORLD_REPLAY_SESSION_READY_TIMEOUT_SECONDS` caps how long session creation and proxying wait for pool endpoints
  before returning a retryable 503.
- `COWORLD_REPLAY_SESSION_TTL_SECONDS` caps how long a replay WebSocket proxy session can stay open.
- `STATS_SERVER_URI` defines the public API origin used for the returned viewer URL.

The replay proxy path is public because iframe and browser WebSocket requests cannot attach Observatory API auth
headers. The full replay session UUID in the returned URL is the temporary capability to reach that replay session, and
the URL includes the replay URI consumed by the game-owned replay viewer. The proxy rejects browser attempts to reach
`__coworld/*` control routes. The proxy route is intentionally excluded from generated OpenAPI clients because it serves
arbitrary game HTML and WebSocket traffic, not a typed JSON API.

The proxy keeps replay networking centralized:

- Session creation still goes through the normal Observatory API route, which creates or reuses the replay pool in the
  tournament cluster.
- The returned iframe URL stays on the Observatory API origin, so no per-session DNS record, wildcard host, or Ingress
  is required for replay workers.
- HTTP requests are forwarded through the Kubernetes Service proxy endpoint for the replay pool.
- WebSocket upgrade requests use the same public path and are tunneled to the same Kubernetes Service proxy endpoint.

Episode details also show the equivalent `uv run coworld replay <coworld-id> <replay-uri>` command for running the same
replay locally. The local path downloads the public Coworld manifest and materializes the replay artifact on the
developer machine instead of creating a hosted Kubernetes replay session.

## Commissioners

Commissioners are game-engine agnostic. They schedule and finalize rounds over v2 policy memberships:

- Scheduling chooses entrants, per-slot policy order, and round shape.
- Coworld-specific behavior enters when the pipeline resolves the league game's Coworld name for pool and episode
  execution.
- Finalization receives normalized episode results and writes round rankings/scores.
- `on_round_completed` may create follow-up rounds or graduation changes depending on the commissioner mixins.

Current v2 commissioner implementations live in `v2/commissioners.py`. They compose scheduling and round-completion
mixins such as random scheduling, percentile graduation, win-streak graduation, and top-k playoff scheduling.

AmongThem currently has a game-specific commissioner adapter while the generic WebSocket-driven commissioner runtime is
still landing. See `AMONGTHEM_COMMISSIONER.md` for the adapter goals, protocol-shaped interface, scoring rules, and
migration path to the container commissioner runtime.
