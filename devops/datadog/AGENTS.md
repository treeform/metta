# Datadog Monitors-as-Code

## Overview

Monitor definitions live in the `monitors/` package as Pydantic `MonitorSpec` models grouped by domain (`k8s.py`, `tournament.py`, `observatory.py`, `stable.py`). Each submodule exposes `get_monitors() -> list[MonitorSpec]`. The CLI (`cli.py`) syncs them to Datadog via `monitors_client.py`. Production sync runs on every merge to main.

## Preview System (Spec 0036)

PRs that change files under `monitors/` automatically get preview monitors created in Datadog:

- **Trigger:** `pull_request` in `sync-datadog-monitors.yml` — runs from the PR branch so monitor code changes (refactors, multi-file splits) don't cause cross-branch compatibility issues
- **Diffing:** `monitor_diff.py` compares branch configs against live production monitors fetched from Datadog API (tagged `env:production,managed-by:code`). Only monitors with meaningful changes (query, thresholds, options) get previews. Cosmetic changes (name, message, tags, priority) are ignored.
- **Preview transform:** `monitor_preview.py` creates muted copies with `[Preview PR#N]` prefix, `draft_status: "draft"`, no priority (None), `env:preview` + `pr:N` tags
- **PR comment:** Posted/updated with added/changed/deleted summary and Datadog links
- **Cleanup:** On PR close via workflow + daily janitor (`cleanup-datadog-previews.yml`)

## Commands

```bash
# Production sync (runs on main merge)
uv run python -m devops.datadog.cli monitors sync --prune yes

# Preview sync (runs on PR)
uv run python -m devops.datadog.cli monitors sync --preview --pr 123

# Dry-run preview (no sync API calls, still diffs against live production monitors)
uv run python -m devops.datadog.cli monitors sync --preview --pr 123 --dry-run

# Cleanup previews for a PR
uv run python -m devops.datadog.cli monitors preview cleanup --pr 123

# Cleanup orphaned previews (daily janitor)
uv run python -m devops.datadog.cli monitors preview cleanup-orphaned
```

## Synthetics & Status Page Integration (Spec 0035)

Synthetic test definitions live in `synthetics/tests.py` as `SyntheticTest` Pydantic models. Each test has an optional `status_page` field (`StatusPageMapping`) with a `page_id` and `component_id`. When set, `to_dict()` auto-injects the `@workflow-monitor-status-page-automation(pageId="...",componentId="...")` handle into the test's `message` field during sync.

Page and component IDs are hardcoded constants in `synthetics/tests.py`, discovered via:

```bash
# List all status pages
uv run python -m devops.datadog.cli statuspages list

# List components for a specific page
uv run python -m devops.datadog.cli statuspages list --page-id <PAGE_ID>
```

The `statuspages_client.py` uses raw HTTP to the v2 Status Pages API (no SDK support).

## Workflow Automations

Case Management notification workflows (Case -> Discord) are defined in `workflows/sync_notifications.py`. The sync is diff-based: it fetches live workflows from Datadog, matches by `handle`, and only creates/updates workflows that differ.

```bash
# Sync workflow definitions to Datadog
uv run python -m devops.datadog.cli workflows sync

# Dry-run (shows what would change)
uv run python -m devops.datadog.cli workflows sync --dry-run

# List all workflows
uv run python -m devops.datadog.cli workflows list
```

The `workflows_client.py` uses raw HTTP to the v2 Workflows API (no SDK support). Discord webhook URL is loaded from AWS Secrets Manager (`discord/channel-webhook/infra-alerts`).

## Key Files

| File | Purpose |
|------|---------|
| `monitors/` | MonitorSpec definitions (Pydantic models grouped by domain) |
| `monitors/monitor_model.py` | `MonitorSpec`, `MonitorOptions`, `MonitorType` models |
| `monitor_diff.py` | Diffing logic (added/changed/deleted/unchanged) |
| `monitor_preview.py` | Preview transform, production monitor loading, PR comment |
| `cli.py` | CLI commands for sync, preview, cleanup |
| `monitors_client.py` | Datadog API client (list, create, update, delete) |
| `synthetics/` | Synthetic test definitions (`SyntheticTest`, `StatusPageMapping` models) |
| `synthetics_client.py` | Datadog Synthetics API client |
| `statuspages_client.py` | Datadog Status Pages API client (raw HTTP, v2) |
| `workflows/` | Workflow automation definitions (Case -> Discord notifications) |
| `workflows_client.py` | Datadog Workflows API client (raw HTTP, v2) |
| `github_client.py` | GitHub API client (PR state checks for janitor) |

## Testing

```bash
metta pytest tests/devops/datadog/ -v
```

Tests cover diffing logic, preview transforms, and PR comment formatting. No API mocking needed — all tested modules are pure logic.
