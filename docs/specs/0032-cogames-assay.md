# Cogames Assay

> Status: Draft
> Author: Akshay
> Created: 2026-03-16

## Summary

Cogames Assay is a server-side policy diagnostics service. Given a policy version and a named mission set, it dispatches episode jobs, collects results, and produces axis scores and a doctor note — all without a researcher running anything locally. Results appear on the policy's profile page. The submission backend fires an assay automatically on every `cogames submit` so every submitted policy gets a diagnostic pass regardless of CLI version.

## Problem

Policy diagnostics are local-only today. Researchers run `cogames diagnose` on their machine, which takes manual effort and produces results only they can see. When game rules change across compat versions, regressions in policy behavior go undetected until they surface in live tournament matches — at which point it's too late.

Three specific failures:

1. Diagnostics aren't produced automatically. Researchers have to remember to run them.
2. There is no structured diagnostic data in the database. The vibeservatory diagnose panel just serves pre-uploaded zip files from disk.
3. There is no comparison across compat versions. We can't tell whether a game update changed how policies score.

## Goals

- [ ] Server-side assay runs triggered automatically by the submission endpoint and on demand via API
- [ ] Structured results (axis scores + doctor note) stored in the database and surfaced on the policy profile page
- [ ] A canonical mission set per season, versioned and frozen at season creation time
- [ ] `cogames assay POLICY` CLI command for on-demand runs

## Non-Goals

- Training-loop integration (triggering assay from training checkpoints)
- Game regression testing (using assay results to detect when a game update breaks expected behaviors)
- Stage 2 social coordination probes (multi-policy episodes, deferred to follow-up)
- Replacing local `cogames diagnose` — it continues to work for local iteration

## Solution

### Scan / Diagnose Split

Emmett's split: **scan** runs the episodes and collects raw results; **diagnose** analyzes those results. Keeping them separate means scan can eventually be embedded in a training loop independently of the full analysis pass.

```
Submit endpoint or API call
        │
        ▼
  POST /assay/runs  ──►  AssayRun (pending)
        │
        ▼
  Resolve mission set  ──►  Deserialize frozen env configs
        │                    Create N episode jobs via POST /jobs/batch
        │                    (mission × cog_count × episodes_per_case)
        ▼
  AssayRun (scanning)  ──►  Track job completions
        │
        ▼  all jobs done
  AssayRun (diagnosing)  ──►  Run analysis on collected episode metrics
        │
        ▼
  AssayRun (completed)  ──►  Result written (scores + doctor note)
```

Scan reuses the existing episode job system — no new job type. Each job is created exactly as tournament jobs are: the frozen `MettaGridConfig` from the mission set JSONB is deserialized and injected into the job's `env` field, alongside `policy_uris`, `assignments`, and `seed`. Jobs are tagged with `assay_run_id`, `mission_name`, and `cog_count` so they can be grouped during analysis.

`assignments = [0] * num_agents` for every job — all agents run the same policy. This is intentional: assay is single-policy diagnostics, not multi-policy matchups. Stage 2 social probes (multi-policy) are a non-goal for v1.

Diagnose runs as a server-side background task (not a k8s job). It reads `EpisodePolicyMetric` rows from the database and runs the axis scoring logic. The analysis functions are extracted from `cogames.diagnose` into `common/` in a form that takes structured metric dicts — no `CoGameMission` or `CvCMission` imports, just numbers. `cogames.diagnose` then imports the scoring math from `common/` while keeping its own mission-loading logic. This satisfies the import linter contracts: `common/` stays independent of `cogames`, and `app_backend` can call the scoring code without touching `cogames` at all.

### Stored Maps, Not Generators

Tournament generates maps procedurally via seeded `MapGen` factory functions. Assay mission sets instead store **frozen, fully-resolved env configs** — the concrete `MettaGridConfig` output of calling `make_env()` on a mission class, serialized to JSON with the map grid embedded as a string.

This matters because a seeded generator produces a different map if generation code changes between compat versions. Storing the resolved config guarantees the same physical map is used every time.

A single frozen `MettaGridConfig` is a few KB of JSON (ASCII map + metadata). For `cvc_evals` at 15 missions, the full `missions` JSONB column is on the order of 50–100 KB — well within Postgres inline JSONB limits. No S3 indirection needed.

A `cogames mission-set freeze` CLI command runs at season creation time. It calls `make_env()` on each mission class in a given set, serializes the output, and POSTs to the backend to create an `AssayMissionSet` row. Richard owns this process.

### Metric Availability

The diagnose scoring axes require specific metrics from two tables:

- **`EpisodeAgentMetric`** (per-agent): `action.move.success`, `action.failed`, `status.max_steps_without_motion`, `reward`. Used for efficiency, control, and stability axes.
- **`EpisodePolicyMetric`** (per-episode): `reward` per episode. The stability axis needs `reward_variance` — the variance of per-episode reward across all episodes of the same (mission, cog_count) case. This is not stored in `EpisodeAgentMetric`; it is computed in the analysis phase by querying `EpisodePolicyMetric` and grouping by the `mission_name` and `cog_count` tags on `AssayJob`.

The episode runner already emits per-agent stats via `results.stats["agent"][agent_id]` — confirming these are present is a prerequisite before implementation starts. If any metric name is missing, the episode runner needs a patch first.

### Data Model

Three new tables plus one column addition:

**`assay_mission_sets`** — a named, versioned list of missions. Columns: `id` (UUID PK), `name` (unique slug, e.g. `"cvc_evals_v1"`), `compat_version`, and `missions` JSONB array. Each element is a `MissionSpec` (see below). The `name` slug is what the CLI `--mission-set NAME` flag accepts and what appears in the API.

**Season default link**: the existing `seasons` table gets an `assay_mission_set_id UUID FK` column pointing to `assay_mission_sets.id`. This is set at season creation time (alongside `compat_version`). The submission endpoint reads `season.assay_mission_set_id` directly — no fuzzy lookup by `season_name`.

**`assay_runs`** — one row per policy diagnostic run. Columns: `policy_version_id`, `mission_set_id`, `status` (`pending` → `scanning` → `diagnosing` → `completed` / `failed`), `total_jobs`, `completed_jobs`, `failed_jobs`, `result` (JSONB, see schema below), `error`, and timestamps. `user_id: str` is a Firebase UID, matching the type used in all other models (`JobRequest`, `PolicyVersion`, etc.).

**`assay_jobs`** — join table linking an `AssayRun` to the individual `JobRequest` rows it created. Extra columns: `mission_name` and `cog_count`. Episode data lives in the existing `episodes` and `episode_policy_metrics` tables.

**Pydantic models** for the JSONB columns (serialized to/from the DB columns at the repository layer):

```python
class MissionSpec(BaseModel):
    mission_name: str
    env_config: dict                  # fully resolved MettaGridConfig
    cog_counts: list[int]             # e.g. [1, 2, 4, 8]
    episodes_per_case: int = 3
    max_steps: int = 10000

class AxisScore(BaseModel):
    axis: str
    score: float                      # normalized 0–1
    confirmed: bool                   # False if too few episodes to be reliable

class DoctorNote(BaseModel):
    symptoms: list[str]
    prescriptions: list[str]

class MissionResult(BaseModel):
    mean_reward: float
    timeout_rate: float
    move_success: float

class AssayResult(BaseModel):
    axes: list[AxisScore]
    dominant_issue: str | None
    doctor_note: DoctorNote
    per_mission: dict[str, MissionResult]  # keyed by mission_name
    partial: bool
    episodes_used: int
    episodes_total: int
```

**Result JSONB schema** (when `status = completed`):

```json
{
  "axes": [
    {"axis": "stability", "score": 0.82, "confirmed": true},
    {"axis": "efficiency", "score": 0.61, "confirmed": true},
    {"axis": "control",    "score": 0.74, "confirmed": false}
  ],
  "dominant_issue": "efficiency",
  "doctor_note": {
    "symptoms": ["high timeout rate on territory missions"],
    "prescriptions": ["increase training steps on low-resource maps"]
  },
  "per_mission": {
    "cvc_evals/map_01": {"mean_reward": 12.4, "timeout_rate": 0.33, "move_success": 0.71}
  },
  "partial": false,
  "episodes_used": 178,
  "episodes_total": 180
}
```

The `partial` flag is set to `true` if some episodes failed but enough succeeded to produce scores (see Progress Tracking).

### Progress Tracking

An `AssayTracker` background loop polls for active runs every 10 seconds:

- For each run in `scanning`: sync job statuses from `JobRequest`, update `completed_jobs` / `failed_jobs`. When all jobs are done: if ≤ 20% failed, transition to `diagnosing` with `partial=true` in the result if any failed. If > 20% failed, transition to `failed`.
- For each run in `diagnosing`: if analysis has been running for more than 5 minutes, transition to `failed`. In practice analysis is just aggregating DB rows and should complete in seconds; 5 minutes is a generous safety bound.

`AssayTracker` runs as a **dedicated single-replica process** (same pattern as the `EventProcessor` — a `__main__` entry point deployed as a separate k8s Deployment). It does **not** run inside the API server. The observatory-backend API server runs with multiple replicas; running assay tracking there without a lease/lock mechanism would cause races where multiple replicas advance the same run simultaneously. A dedicated single-replica tracker avoids this entirely, matching the deployment model already used for the job runner. Startup and shutdown follow the same `asyncio.run(_main())` pattern.

### Idempotency

`POST /assay/runs` checks for an existing active run (status in `pending`, `scanning`, or `diagnosing`) for the same `(policy_version_id, mission_set_id)` pair. If one exists, it returns the existing run ID with HTTP 200 rather than creating a duplicate. This means double-submits don't create two assay runs consuming 360 jobs.

### Auth

Assay runs follow the same auth model as tournament submissions:

- `POST /assay/runs`: requires authentication; the requesting user must own the policy version (same check as `POST /seasons/{name}/submissions`).
- `GET /assay/runs/{id}` and `GET /assay/runs?policy_version_id=`: readable by the policy owner and any authenticated user (assay results are not sensitive).
- `GET /assay/mission-sets`: public, no auth required.

### Mission Set Format

Richard produces one `MissionSpec` entry per mission. The `name` slug for the mission set (e.g. `"cvc_evals_v1"`) must be chosen at creation time — it's used by the CLI `--mission-set NAME` flag and cannot be changed after the set is frozen. Required fields per entry match the `MissionSpec` model above: `mission_name`, `env_config`, `cog_counts`, `episodes_per_case`, `max_steps`. There is no `metrics_to_record` field — the recording layer stores all agent metrics unconditionally; the analysis phase selects the metrics it needs.

For `cvc_evals` (15 maps × 4 cog counts × 3 episodes) this is ~180 jobs per assay run. For `diagnostic_evals` (13 missions × 1 cog count × 3 episodes), ~39 jobs. Both are within the existing job system's capacity.

### API

```
POST /assay/runs
  { "policy_version_id": UUID, "mission_set_id": UUID }
  → HTTP 201 { "id": UUID, "status": "pending", "total_jobs": int, "created": true }
  → HTTP 200 { "id": UUID, "status": ..., "total_jobs": int, "created": false }
    (HTTP 200 when an active run already exists for this (policy_version_id, mission_set_id))

GET /assay/runs/{id}
  → AssayRun with status, progress, and result when completed

GET /assay/runs?policy_version_id={uuid}
  → list of AssayRuns for a policy version

GET /assay/mission-sets
  → list of mission set summaries including id and name slug (no auth required)

GET /assay/mission-sets/{id}
  → full mission set including frozen mission specs
```

`mission_set_id` is always a UUID — never null. Callers resolve the default before calling POST:

- **Submission endpoint**: reads `season.assay_mission_set_id` directly and passes it.
- **CLI `cogames assay POLICY`** (no `--mission-set`): looks up the policy version's season, fetches `season.assay_mission_set_id` via `GET /seasons/{name}`, and passes the UUID.
- **CLI `cogames assay POLICY --mission-set NAME`**: calls `GET /assay/mission-sets`, finds the entry with matching `name` slug, and passes its `id` UUID.

HTTP 201 vs 200 lets callers distinguish a newly created run from an existing one without parsing the body. The `created` field in the response body provides the same signal for callers that don't inspect status codes.

The submission endpoint (`POST /tournament/seasons/{name}/submissions`) fires `POST /assay/runs` server-side after a successful submission using `season.assay_mission_set_id`. The submission response includes the assay run ID. The CLI doesn't trigger the assay itself.

CLI:

```
cogames assay POLICY                     # trigger assay, resolves default mission set from policy's season
cogames assay POLICY --mission-set NAME  # specific mission set by slug
cogames assay POLICY --status            # check status of latest run
```

### Policy Profile

The Observatory policy profile page adds an Assay section showing: a status badge (pending / scanning with progress / completed / failed), axis scores for stability, efficiency, and control (normalized 0–1 with pass/fail), the dominant issue classification, an expandable doctor note, and a per-mission breakdown table. If `partial=true`, a warning banner notes that some episodes failed. Frontend queries `GET /assay/runs?policy_version_id={id}` and renders the latest completed run.

## Future

- **Cancellation**: `POST /assay/runs/{id}/cancel` — transitions to `failed` and best-effort cancels outstanding `JobRequest` rows. Not in v1 but worth adding once runs are used in anger; 180 GPU-minutes of wasted jobs is a real cost.
- **Retention/cleanup**: assay runs accumulate over time. A background cleanup job that archives or deletes runs older than N days (similar to TTL on k8s jobs) should be added before production scale.

## Open Questions

1. **Metric availability confirmation**: Before implementation, confirm that `action.move.success`, `action.failed`, and `status.max_steps_without_motion` are emitted by the standard episode runner and stored in `EpisodeAgentMetric`. If any are missing, the episode runner needs a patch and that work should be scoped first.

2. **Mission set creation workflow**: Assumption is Richard runs `cogames mission-set freeze` at season creation time, calling `make_env()` on each mission class and POSTing the serialized configs. Does this fit his workflow, or should mission sets be seeded differently?
