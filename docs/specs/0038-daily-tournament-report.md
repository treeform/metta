# Daily Tournament Report

> **Status:** Draft **Author:** Akshay Kalapgar **Created:** 2026-04-14

## Summary

Automated daily report summarizing tournament health and activity, delivered as a Google Doc. Gives Emmett and the team
a single place to see what happened each day: operational health (uptime, cost, throughput), submission activity, and
leaderboard changes.

## Problem

There's no consolidated view of daily tournament activity. To understand what happened yesterday you'd need to check
Datadog for health metrics, query the DB for submissions, and look at the leaderboard UI for ranking changes. Emmett
wants a single daily summary for each product surface, starting with the tournament.

## Solution

A daily cron job that queries the app_backend database for the previous day's tournament data, formats it into a
structured report, and writes it to a Google Doc.

### Report Sections

**1. Health & Ops**
- Job throughput: total jobs completed, failed, error rate
- Cost: total USD spent on jobs (from `job_requests.result.cost_usd`)
- Latency: median and p95 job duration (dispatched_at → completed_at)
- Oldest pending job age (peak)
- Error breakdown by type (timeout, OOM, policy_error, crash)

**2. Submissions**
- New policies uploaded (count + list of user/policy names)
- New tournament entries (policies that joined pools)
- Total active players per pool

**3. Leaderboard**
- Current top N rankings per pool (rank, policy name, score, match count)
- Rank changes from previous day (who moved up/down)
- New entrants to top N

**4. Matches**
- Total matches completed
- Matches per pool
- Average scores

### Delivery

- **Format:** Google Doc (one persistent doc, appended daily with a dated section header)
- **Schedule:** Daily, runs after tournament day boundary (e.g., 6 AM UTC)
- **Auth:** TBD (Google Workspace OAuth or service account)

## Goals

- [ ] Cron job runs daily and appends a dated section to a Google Doc
- [ ] Report covers health (jobs, cost, errors), submissions, and leaderboard
- [ ] Leaderboard section shows rank changes vs previous day
- [ ] V1 covers freeplay tournaments; team tournament support is a follow-up
- [ ] Dry-run mode that prints report to stdout without writing to Google

## Non-Goals

- Real-time dashboard (this is a daily batch summary)
- Reports for non-tournament product surfaces (future work)
- Alerting on anomalies (Datadog monitors handle that)
- Historical trend charts (doc is text-based)
- Team tournament leaderboards (different scoring model — follow-up after freeplay V1)

## Design

### Data Sources

All data comes from the app_backend Postgres DB. No Datadog API needed.

| Section | Tables | Key Queries |
|---------|--------|-------------|
| Job health | `job_requests` | COUNT/AVG grouped by status, date range |
| Cost | `job_requests.result->cost_usd` | SUM over completed jobs in window (note: not all jobs have cost backfilled) |
| Submissions | `policy_versions` | WHERE created_at in window |
| Tournament entries | `pool_players`, `membership_changes` | WHERE created_at in window |
| Leaderboard | `match_players`, `pool_players` | Reuse `get_freeplay_leaderboard_ranks_for_policy_ids()` pattern |
| Matches | `matches` | COUNT grouped by pool, status, date range |

### Architecture

```
app_backend/scripts/daily_tournament_report.py
├── gather_health_stats(session, window) → HealthStats
├── gather_submissions(session, window) → SubmissionStats
├── gather_leaderboard(session, window) → LeaderboardStats
├── format_report(stats) → str (markdown-ish text)
└── write_to_google_doc(doc_id, content)
```

- Rank change tracking: freeplay leaderboards are cumulative (all eligible completed matches, not just one day's).
  To compute deltas, run the same leaderboard query at two cutoffs: all matches completed before yesterday's boundary
  vs all matches completed before today's boundary. Diff the two snapshots to get rank movement and new entrants.
- Single script, same pattern as `cleanup_assay_runs.py` and `backfill_job_metrics.py`
- Sync DB via `get_sync_db_url()` + `Session(engine)`
- Google Docs API via `google-api-python-client`
- K8s CronJob deployment (same chart as other cronjobs)

### Google Doc Format

Each daily run appends a section like:

```
---
## 2026-04-14 (Monday)

### Health
- Jobs: 342 completed, 12 failed (3.4% error rate)
- Cost: $47.23
- Median duration: 4m 12s | P95: 18m 30s
- Errors: 5 timeout, 3 OOM, 2 policy_error, 2 crash

### Submissions
- 3 new policies uploaded (alice/explorer-v2, bob/gatherer-v7, carol/hybrid-v1)
- 2 new tournament entries

### Leaderboard (arena-freeplay)
| Rank | Policy | Score | Δ |
|------|--------|-------|---|
| 1 | alice/explorer-v2 | 847.3 | +2 ↑ |
| 2 | dave/collector-v4 | 831.1 | — |
| 3 | bob/gatherer-v5 | 819.7 | -1 ↓ |

### Matches
- 156 completed across 2 pools
```

### Configuration

- `GOOGLE_CREDENTIALS_JSON`: path or secret for Google API credentials
- `TOURNAMENT_REPORT_DOC_ID`: Google Doc ID to append to
- `--dry-run`: print to stdout instead of writing
- `--date YYYY-MM-DD`: override which day to report on (default: yesterday)

## Open Questions

1. One Google Doc appended daily, or a new doc per day/week?
2. Should we also post a short summary to Discord with a link to the doc?
3. Which pools/seasons should be included — all active, or a configured list?
4. What's the desired top-N for leaderboard (5? 10? all?)?
5. Should the report include per-user cost breakdowns, or just totals?
