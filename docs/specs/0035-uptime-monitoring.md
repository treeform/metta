# Uptime Monitoring (Sentinel)

> **Status:** Draft **Author:** Eckhardt Scheffer **Created:** 2026-03-26

## Summary

Sentinel is a public uptime monitoring system that gives Softmax platform users real-time visibility into service
health via a Datadog Status Page at `status.softmax.com`. It uses Datadog Synthetic tests to continuously exercise
public endpoints, maps existing Datadog monitors to status page components for internal health signals, and surfaces
External Provider Status for AWS, GitHub, and PyPI. Users can subscribe to incident notifications, and Softmax employees
can acknowledge incidents and post updates through Datadog's incident management workflow.

## Problem

Softmax has extensive internal monitoring — 25+ Datadog monitors (`devops/datadog/monitors.py`), stable function checks
(`devops/stable/function_checks/`), and a Prometheus/Grafana stack — but none of this is visible to users.

- **No external visibility.** When services degrade, users discover it by experiencing failures themselves. There is no
  status page, no uptime dashboard, and no way for a user to check "is Softmax down right now?"
- **No incident communication channel.** Maintenance windows, outage acknowledgments, and ETAs are communicated ad-hoc
  via Discord. There is no centralized place for users to check incident status or subscribe to updates.
- **Internal-only, engineering-focused naming.** Existing monitors use names like "Observatory API 5xx Density" and
  "Job Queue Buildup" that are meaningless to end users.
- **Shallow health checks.** The `health_server.py` used by background workers (K8s event processor, job watcher,
  tournament commissioner) only checks heartbeat staleness for K8s liveness probes. The public-facing
  `softmax.com/api/health` endpoint (served by the Next.js frontend) pings the DB but runs on a slow stable-check
  schedule, not continuous synthetic monitoring. Neither mechanism distinguishes between subsystem health (API core vs.
  submissions vs. tournament scoring).
- **No SLA tracking.** No historical uptime percentage data exists. No way to derive SLA commitments or track
  reliability trends over time.
- **No external dependency tracking.** AWS outages, GitHub OAuth failures, and PyPI downtime all affect the platform but
  are invisible alongside Softmax's own status.

## Solution

Deploy a **Datadog Status Page** at `status.softmax.com` that presents platform health organized into user-friendly
component groups: Website, Platform API, Tournament, and Replays.

Configure **Datadog Synthetic Monitoring** (HTTP tests) to continuously hit public endpoints at 1–5 minute intervals
from multiple geographic locations.

Map **existing Datadog monitors** directly to status page components for internal health signals. The monitors in
`devops/datadog/monitors.py` already track queue depth, dispatch activity, scoring backlog, and recording failures with
well-tuned thresholds — there is no reason to duplicate this logic in a separate service. When a monitor enters warn or
alert state, the corresponding status page component degrades automatically.

Surface **External Provider Status** for AWS, GitHub (OAuth), and PyPI via Datadog's third-party status integration.

Enable **incident management** through Datadog's Status Page incident workflow: acknowledge, update, resolve. External
users subscribe via email; internal team receives Discord + on-call alerts through existing webhooks.

## Goals

- [ ] Public status page live at `status.softmax.com` with all component groups
- [ ] Datadog Synthetic tests configured for each public endpoint component, running every 1–5 minutes
- [ ] Existing Datadog monitors mapped to tournament and internal status page components
- [ ] Status page component statuses driven by synthetic test results and/or monitor states
- [ ] External provider status (AWS, GitHub, PyPI) visible on the status page
- [ ] Users can subscribe to status notifications via email
- [ ] Historical uptime percentages visible per component
- [ ] Maintenance announcement capability functional
- [ ] Incident management workflow documented and operational
- [ ] All component names use simple, user-facing language — no internal codenames

## Non-Goals

- **Replacing existing Datadog monitors or stable checks.** Sentinel complements internal alerting; it does not replace
  it. The monitors in `monitors.py` continue to page the engineering team via Discord/on-call.
- **Auto-remediation.** Sentinel reports status. It does not restart services or scale infrastructure.
- **Per-user status.** This is a platform-level status page, not a per-account dashboard ("your submission is stuck").
- **Custom status page frontend.** Use Datadog's built-in Status Pages product. Do not build a bespoke UI.
- **Monitoring training infrastructure.** GPU clusters, training runs, and W&B are internal tooling, not user-facing.
- **Mobile push notifications.** Email subscription is sufficient for launch.
- **Building a gateway service.** All health signals come from existing monitors and direct synthetic tests against
  public endpoints. No new backend service is needed.

## Design

### Architecture

```
External User  ──>  status.softmax.com (Datadog Status Page)
                          │
                    Component statuses driven by
                     ╱              ╲
        Datadog Synthetic Tests     Existing Datadog Monitors
        (HTTP, multi-region)        (from monitors.py)
              │                           │
        Public endpoints            Internal metrics
        - softmax.com               - job.outstanding_count
        - softmax.com/api/health    - job.state_transition
        - S3 canary replay          - tournament.unscored_completed_matches
                                    - episode recording failure logs
```

**Public endpoint components** (Website, API, Replays) are driven by Synthetic HTTP tests that hit endpoints directly
from external Datadog locations — verifying what users actually experience.

**Internal health components** (Tournament group) are driven by existing Datadog monitors that already track queue depth,
dispatch activity, scoring backlog, and recording failures. These monitors are mapped to status page components using
Datadog's native monitor-to-component integration, so their alert states automatically update the status page.

### Status Page Components

All component names are user-facing. No internal codenames.

#### Group: Website

| Component | User-Facing Name | What It Checks |
|-----------|-----------------|----------------|
| softmax.com | **Website** | HTTP 200 on `https://softmax.com` and `https://softmax.com/api/health` returning `{"status":"healthy","database":"connected"}` |

Check type: Direct Datadog Synthetic HTTP test.
Frequency: 1 minute.

#### Group: Platform API

The Observatory Backend (`app_backend/`) is split into two user-facing components reflecting distinct failure modes.

| Component | User-Facing Name | What It Checks |
|-----------|-----------------|----------------|
| API health | **API** | Synthetic test hits `https://softmax.com/api/health` and asserts a 200 response with `database: connected`. Combined with the existing `observatory_api_5xx_density_monitor()` and `observatory_api_reachability_drop_monitor()` monitors for deeper signal |
| Seasons | **Seasons & Leaderboards** | Synthetic test hits `https://softmax.com/api/tournament/seasons` and verifies a non-empty JSON response |

Check type: Direct Datadog Synthetic HTTP tests + existing monitors.
Frequency: 1 minute for API, 5 minutes for Seasons.

**Mapped monitors:**
- `observatory_api_5xx_density_monitor()` → API component (alert = outage)
- `observatory_api_reachability_drop_monitor()` → API component (alert = outage)

#### Group: Tournament

All tournament components derive health directly from existing Datadog monitors in `devops/datadog/monitors.py`. No
synthetic tests needed — these monitors already run continuously and have well-tuned thresholds.

| Component | User-Facing Name | Driving Monitor | Degraded | Outage |
|-----------|-----------------|-----------------|----------|--------|
| Queue | **Match Queue** | `job_queue_buildup_monitor()` + `job_high_pending_queue_monitor()` | High pending (> 100) | Queue buildup (> 280 outstanding) |
| Dispatch | **Match Processing** | `tournament_dispatch_activity_drop_monitor()` | — | No dispatches in 30 min |
| Scoring | **Scoring** | `tournament_unscored_completed_matches_monitor()` | > 50 unscored (warning) | > 80 unscored (critical) |
| Episodes | **Episode Recording** | `episode_recording_failures_monitor()` | — | > 3 failures in 5 min |

Check type: Existing Datadog monitors mapped to status page components.

**Monitor-to-status mapping:** Datadog Status Pages support mapping monitor states to component statuses. A monitor in
`warn` state maps to "degraded performance" and `alert` state maps to "major outage." Monitors that only have a
critical threshold (no warning) will transition directly from operational to outage.

**Tournament idle state:** When no tournament season is active, these monitors naturally stay quiet (no queue buildup, no
dispatch expected, no scoring backlog). The monitors already handle this correctly — `tournament_dispatch_activity_drop_monitor()`
only alerts when there *should* be activity. If false alerts during legitimate idle periods become an issue, the monitors
themselves should be updated with muting rules rather than adding a separate detection mechanism.

**Threshold sources** (these are the existing monitor thresholds, not new values):
- 280 outstanding → `job_queue_buildup_monitor()` critical threshold
- 100 pending → `job_high_pending_queue_monitor()` critical threshold
- 50/80 unscored → `tournament_unscored_completed_matches_monitor()` warning/critical thresholds
- 30 min no dispatch → `tournament_dispatch_activity_drop_monitor()` window
- 3 recording failures → `episode_recording_failures_monitor()` critical threshold (>3 in 5 min)

#### Group: Replays

| Component | User-Facing Name | What It Checks |
|-----------|-----------------|----------------|
| Mettascope | **Replay Viewer** | HTTP HEAD on a designated canary replay file (`.json.z`) in the S3 replays bucket via its public URL |

Check type: Direct Datadog Synthetic HTTP test.
Frequency: 5 minutes.

The canary replay is a small, permanent fixture in the replays S3 bucket — not a rotating tournament replay. This
isolates the probe from tournament activity. The synthetic test checks S3 public accessibility directly; the canary file
must be in a publicly readable bucket to make this check meaningful.

#### External Providers

Surfaced via Datadog External Provider Status integration or manual RSS feed polling:

| Provider | What It Tracks | Source |
|----------|---------------|--------|
| **AWS** | us-east-1 service health (EC2, EKS, S3, RDS) | AWS Health Dashboard |
| **GitHub** | OAuth / API availability | githubstatus.com |
| **PyPI** | Package index availability | status.python.org |

### Synthetic Tests as Code

Define Datadog Synthetic tests in `devops/datadog/synthetics.py`, following the same as-code pattern used in
`devops/datadog/monitors.py`:

- Each test is a function returning a configuration dict
- `get_all_synthetic_configs()` collects them
- New CLI subcommands: `synthetics sync`, `synthetics list` in `devops/datadog/cli.py`
- New client: `devops/datadog/synthetics_client.py` wrapping `SyntheticsApi`
- Sync command: `uv run python -m devops.datadog.cli synthetics sync`

Each synthetic test specifies:
- URL, method, headers
- Assertions (status code 200, response body checks)
- Frequency (1 or 5 minutes)
- Locations (at minimum `aws:us-east-1` and `aws:eu-west-1`)
- Tags (`managed-by:code`, `service:sentinel`)
- **Retry on failure:** 1 retry after 500ms (avoids transient network blips triggering status page changes)
- **Alert after:** 2 consecutive failures from 2+ locations (consensus requirement prevents single-location network
  issues from causing false downgrades)

### Status Page Configuration

The Datadog Status Page is configured via the Datadog UI (not API-manageable as code today):

1. Create status page with subdomain `status.softmax.com`
2. DNS: CNAME record `status.softmax.com` → Datadog's status page hosting endpoint
3. Create component groups: Website, Platform API, Tournament, Replays, External Providers
4. Map each Synthetic test and/or monitor to its status page component
5. Enable email subscription
6. Configure incident templates for common failure modes:
   - Planned maintenance
   - Service degradation (partial)
   - Major outage
7. Branding: Softmax logo, color scheme

### Relationship to Existing Monitors

Sentinel does not replace any existing monitors. Internal monitors continue to alert the engineering team via
Discord/on-call. The key change is that some monitors are *additionally* mapped to status page components to provide
user-facing visibility.

| Existing Monitor | Status Page Component | Relationship |
|-----------------|----------------------|-------------|
| `[Tournament] Job Queue Buildup` | Match Queue | Monitor mapped directly to component |
| `[Tournament] High Pending Queue` | Match Queue | Monitor mapped directly to component |
| `[Tournament] No Jobs Dispatched in 30m` | Match Processing | Monitor mapped directly to component |
| `[Tournament] Completed Matches Waiting for Scores` | Scoring | Monitor mapped directly to component |
| `[Tournament] Episode Recording Failures` | Episode Recording | Monitor mapped directly to component |
| `[Observatory API] High 5xx Density` | API | Monitor mapped directly to component |
| `[Observatory API] Reachability Drop` | API | Monitor mapped directly to component |
| `[Kubernetes] Deployment Replicas Down` | (none) | Internal infrastructure — not user-facing |
| `[Stable] softmaxdotcom healthcheck` | Website | Stable check continues on its own schedule as deeper test |

### Relationship to Existing Stable Checks

The existing `softmaxdotcom.py` and `cogames_submission.py` stable function checks remain as deeper integration tests
running on their own schedule. They are more thorough (e.g., `cogames_submission.py` uploads an actual canary policy
and waits for match completion). Synthetic tests are intentionally lighter and faster since they run every 1–5 minutes.

### Rollout

1. **Phase 1 — Synthetic Tests:** Define and deploy Datadog Synthetic tests targeting public endpoints. Run for a
   burn-in period to verify they stay green under normal conditions.
2. **Phase 2 — Monitor Mapping:** Map existing tournament and API monitors to status page components. Verify that
   monitor state transitions correctly update component statuses.
3. **Phase 3 — Status Page:** Create the Datadog Status Page, configure DNS for `status.softmax.com`. Soft launch to
   internal team.
4. **Phase 4 — Public Launch:** Announce status page to users. Enable subscriptions. Document incident management
   workflow for the team.

### Key Files

| File / Directory | Action |
|-----------------|--------|
| `devops/datadog/synthetics.py` | New — Synthetic test definitions as code |
| `devops/datadog/synthetics_client.py` | New — Datadog Synthetics API client |
| `devops/datadog/cli.py` | Modify — add `synthetics sync` / `synthetics list` subcommands |

## Open Questions

1. **Tournament idle state.** When no season is active, tournament monitors should stay quiet naturally. If they don't,
   we should add muting rules to the monitors themselves rather than building separate idle-detection. Need to verify
   that `tournament_dispatch_activity_drop_monitor()` does not fire during legitimate idle periods — its current query
   (`sum(last_30m) < 1`) will alert whenever there are no dispatches, regardless of whether a season is active. This
   monitor may need a conditional mute or a query adjustment gated on season activity.

2. **Browser tests for softmax.com.** A Datadog Browser Test would catch JavaScript rendering failures, not just HTTP
   200s. Browser tests are slower and more expensive. Recommendation: start with HTTP tests; add a browser test for
   the homepage later if JS-level failures become a recurring concern.

3. **Datadog pricing tier and cost.** Datadog Status Pages and Synthetic Monitoring may require specific plan tiers.
   Estimated volume: ~5 Synthetic HTTP tests, 2 locations each, running at 1–5 minute intervals. Verify the current
   account includes these features and get a cost estimate before proceeding.

4. **Canary replay file.** The Mettascope probe checks a designated canary replay in S3. Should this be a
   purpose-built small replay committed as a fixture, or a snapshot of a real tournament replay? A purpose-built
   fixture is more predictable. The file must be in a publicly readable bucket.

5. **Monitor-to-component mapping granularity.** Datadog allows mapping multiple monitors to a single component (worst
   state wins). Verify that the warn→degraded and alert→outage mapping works as expected for all monitor types,
   particularly log-based monitors like `episode_recording_failures_monitor()` which may behave differently from
   metric query monitors.

6. **Incident responsibility policy.** Who acknowledges incidents? Who posts updates? How are resolution actions
   logged? This is an operational process question that should be documented separately but is a prerequisite for the
   status page being useful.
