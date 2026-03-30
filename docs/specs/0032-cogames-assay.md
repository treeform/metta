# Cogames Assay

> Status: Implemented
> Author: Akshay
> Created: 2026-03-16
> Updated: 2026-03-25

## Summary

Cogames Assay is a server-side policy diagnostics service. Given a policy version and a list of mission specs, it dispatches episode jobs and tracks their completion. The CLI `cogames assay submit` command triggers an assay run on demand. Axis scoring and the doctor note are deferred to a follow-up PR.

## Problem

Policy diagnostics are local-only today. Researchers run `cogames diagnose` on their machine, which takes manual effort and produces results only they can see. When game rules change across compat versions, regressions in policy behavior go undetected until they surface in live tournament matches.

## Goals

- [x] Server-side assay runs triggered on demand via CLI and API
- [x] Named, idempotent runs with live completion tracking (no background tracker needed)
- [x] Structured results (axis scores + per-mission metrics) via `GET /assay/runs/{id}/results`

## Non-Goals

- Training-loop integration (triggering assay from training checkpoints)
- Game regression testing (using assay results to detect when a game update breaks expected behaviors)
- Stage 2 social coordination probes (multi-policy episodes, deferred to follow-up)
- Replacing local `cogames diagnose` — it continues to work for local iteration
- Automatic assay-on-submit (requires a server-side mission config source; deferred to follow-up)

## Solution

### Architecture: Dumb Batch Runner

AssayRun is a **dumb episode batch runner**. Its only job is to dispatch N episode jobs. It does not store diagnosis results — scoring is deferred to a follow-up PR.

```
CLI: cogames assay submit POLICY
        │  builds MissionSpec list locally from cogames config
        │
        ▼
  POST /assay/runs
        │  creates AssayRun + AssayJob rows
        │  dispatches episode jobs inline (asyncio.to_thread)
        ▼
  AssayRun (pending)
        │
        ▼  all jobs done (derived from live job counts on read)
  AssayRun (completed or failed)
```

### Status Derivation

Episode jobs are dispatched **inline** at `POST /assay/runs` time via `asyncio.to_thread`. The run starts in `pending` status.

Status is derived **on read** from live job counts. `GET /assay/runs/{id}` joins `AssayJob` → `JobRequest` to count completed/failed jobs. When `completed + failed >= total_jobs`: if > 20% failed → `failed`, otherwise → `completed`.

GET endpoints **opportunistically materialize** terminal status: when a read detects that all jobs are done, it writes the derived status back via a separate writer session so the dedup index releases the run name. `POST /assay/runs/{id}/finalize` is also available as an explicit write path (the CLI calls it from `--watch`). Either path is sufficient — GETs ensure runs don't stay permanently pending even if no one calls finalize.

### Missions Passed Inline

The caller passes mission specs directly in the `POST /assay/runs` body. The CLI builds the mission list locally from the installed cogames config. Each `MissionSpec` is one fully frozen env config.

Jobs per run = `sum(mission.num_episodes for mission in request.missions)`.

`AssayRun` stores no mission payload. Individual job↔mission associations are tracked via `AssayJob.mission_name`.

### Data Model

Two new tables:

**`assay_runs`** — one row per diagnostic run. Columns: `id` (UUID PK), `policy_version_id`, `user_id`, `name` (optional label), `compat_version` (optional), `status` (`pending` → `completed` / `failed`), `total_jobs`, `error`, and timestamps.

**`assay_jobs`** — join table linking an `AssayRun` to the individual `JobRequest` rows it created. Extra column: `mission_name`.

```python
class MissionSpec(BaseModel):
    mission_name: str       # e.g. "cvc_evals.eval_balanced_spread", min_length=1
    env_config: dict        # fully resolved MettaGridConfig
    num_episodes: int = 3   # gt=0
    max_steps: int = 10000  # gt=0
```

### Idempotency

`POST /assay/runs` supports optional named deduplication. If `name` is provided, the endpoint checks for an existing active run (`status = 'pending'`) for the same `(policy_version_id, compat_version, name)` triple. If one exists, it returns HTTP 409 (conflict). Unnamed runs are always created fresh.

Enforced by a partial unique index: `UNIQUE (policy_version_id, compat_version, name) WHERE status = 'pending' AND name IS NOT NULL`.

### Auth

- `POST /assay/runs`: requires authentication; the requesting user must own the policy version (403 if not).
- `GET /assay/runs/{id}`: owner-only; returns 404 if the run belongs to another user.
- `GET /assay/runs`: always scoped to the caller's own runs. No cross-user querying.
- `POST /assay/runs/{id}/finalize`: owner-only; materializes terminal status to DB.

### API

```
POST /assay/runs
  { "policy_version_id": UUID, "missions": [MissionSpec, ...], "name"?: string, "compat_version"?: string }
  → HTTP 201 AssayRunResponse
  → HTTP 400 if policy version has no uploaded artifact
  → HTTP 403 if caller doesn't own the policy version
  → HTTP 404 if policy version not found
  → HTTP 409 if active named run already exists

GET /assay/runs/{id}
  → AssayRunResponse (with live job counts)
  → HTTP 404 if not found or not owned by caller

GET /assay/runs?policy_version_id={uuid}
  → list[AssayRunResponse] (always scoped to caller)

GET /assay/runs/{id}/results
  → AssayResultsResponse (per-mission metrics + axis scores)
  → HTTP 404 if not found or not owned by caller
  → HTTP 409 if run is still pending

POST /assay/runs/{id}/finalize
  → AssayRunResponse (materializes terminal status)
  → HTTP 404 if not found or not owned by caller
```

### CLI

```
cogames assay submit POLICY                      # build missions locally, POST to /assay/runs
  --source cvc_evals                             # cogames mission set name (default: cvc_evals)
  --name LABEL                                   # optional label for deduplication
  --compat-version V                             # compat version string
  --episodes 3                                   # episodes per mission spec
  --max-steps 10000                              # max steps per episode
  --watch                                        # poll until complete; exits 1 on failure

cogames assay status POLICY_OR_RUN_ID            # check status of latest run for policy, or specific run
cogames assay list [--policy POLICY]             # list assay runs
```

The CLI builds the full mission spec list locally and POSTs it inline. Jobs are dispatched by the API server at POST time; status is derived on read from live job counts.

## Future

- **Doctor note**: full diagnosis with symptoms, prescriptions, probe confirmation capping, and baseline normalization. V1 scoring returns raw axis scores only.
- **Cancellation**: `POST /assay/runs/{id}/cancel` — transitions to `failed` and best-effort cancels outstanding jobs.
- **Auto-trigger on submit**: requires a server-side source of default missions.
- **Retention/cleanup**: background job to archive old runs.
