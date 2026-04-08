# Preview Datadog Monitors from PR Branches

> **Status:** Draft **Author:** Akshay Kalapgar **Created:** 2026-03-31

## Summary

When the Datadog monitor sync workflow runs on a PR that changes monitor definitions, it automatically creates temporary
preview copies of **only the new or meaningfully changed monitors**, posts a PR comment summarizing the diff (with
Datadog links), and cleans up when the PR is closed or merged. This lets teams validate monitor queries in the Datadog UI
before merging without accidentally pushing incomplete monitors to production.

## Problem

The `sync-datadog-monitors.yml` workflow can be triggered manually from any branch via `workflow_dispatch`. When someone
runs it from a PR branch to test their monitor changes, it overwrites the production monitors in Datadog with whatever
the branch defines. This has caused confusion already: a "Stuck Pending Jobs" monitor was pushed to production from a PR
branch before the corresponding code fix was merged, triggering a false alert.

There is no safe way to preview what monitors a PR will create or modify without actually pushing them to production.

## Solution

When the sync workflow runs on a PR that modifies monitor definitions, it:

1. Diffs the branch's monitor configs against production (main branch) configs
2. Creates preview copies of **only monitors with meaningful query changes** (not cosmetic name/message/tag edits)
3. Posts a PR comment summarizing the diff: added, changed, and would-be-deleted monitors with Datadog links
4. Cleans up preview monitors when the PR is closed or merged

The experience for a developer:

1. Open a PR that modifies `devops/datadog/monitors.py`
2. The sync workflow runs automatically (triggered by `paths:` filter on the monitor files)
3. A PR comment appears: "**Monitor Preview:** 1 added, 2 changed, 1 would be deleted" with Datadog links
4. Preview monitors appear in Datadog tagged with `env:preview`, `pr:<number>`, P5 priority
5. Review the monitors in the Datadog UI to verify queries, thresholds, and grouped behavior
6. Preview monitors are cleaned up when the PR is closed/merged (and by a daily janitor as fallback)

## Goals

- [ ] Auto-trigger preview sync when PR changes monitor definition files (via `gh pr diff` self-filtering)
- [ ] Auto-detect PR number from workflow context (no manual input needed)
- [ ] Diff branch configs against live production monitors in Datadog — only create previews for new or meaningfully changed monitors
- [ ] Define "meaningful change" as query, threshold, or behavioral option changes (ignore name, message, tag, priority edits)
- [ ] Create preview monitors with `[Preview PR#N]` name prefix, P5 priority, muted
- [ ] Tag preview monitors with `env:preview`, `pr:<number>`, `monitor_key:<key>`, `managed-by:code`
- [ ] Post a PR comment summarizing the diff: added/changed/deleted with Datadog links
- [ ] Skip modification or pruning of production monitors when running from a PR
- [ ] Clean up preview monitors on PR close/merge via `pull_request` closed event
- [ ] Daily janitor cleans up orphaned previews whose PRs are no longer open
- [ ] Respect Datadog's 1000-monitor hard limit — only create previews for actual changes

## Non-Goals

- Supporting preview monitors for non-PR branches (e.g. local testing)
- Notifications from preview monitors (they are muted/P5)
- Preview monitors for dashboards (follow-up work if this pattern is successful)

## Design

### Preview monitor identity

Each monitor config already carries a `monitor_key:<name>` tag (see `monitors.py`). Preview monitors preserve this base
key and add structured tags for safe identification and per-PR scoping:

| Tag                          | Purpose                                              |
|------------------------------|------------------------------------------------------|
| `env:preview`                | Distinguishes previews from production (`env:production`) — consistent with existing env tagging |
| `pr:<number>`                | Scopes previews to a specific PR for per-PR pruning  |
| `monitor_key:<key>`          | Links preview back to its base monitor for diffing   |
| `managed-by:code`            | Standard tag, shared with production monitors        |

The display name is prefixed with `[Preview PR#N] ` for human readability, but **tags are the primary key** for
matching, updating, and pruning — not the display name.

Note: The hardcoded `env:production` tag has been parameterized in #10611 — `get_all_monitor_configs(env=)` now accepts
an env parameter, so preview monitors can use `get_all_monitor_configs(env="preview")` directly.

### Diffing: only sync meaningful changes

To avoid hitting Datadog's 1000-monitor limit and to keep PR comments useful, the preview workflow only creates monitors
for **meaningful changes** — defined as changes that affect when or how a monitor fires.

Changes that **are** considered meaningful (preview created):
- Query changes
- Threshold changes
- Behavioral option changes (`evaluation_delay`, `require_full_window`, `new_group_delay`, `no_data_timeframe`, etc.)

Changes that are **not** considered meaningful (no preview created):
- Name/title changes
- Message/notification body changes
- Tag-only changes
- Priority changes

The diff algorithm:

1. Load monitor configs from the PR branch (via `get_all_monitor_configs()`)
2. Load live production monitors from the Datadog API (tagged `env:production,managed-by:code`), normalized to code-comparable fields
3. Compare configs keyed by `monitor_key`
4. Classify each monitor as: **added** (new key), **changed** (query/threshold diff), **unchanged**, or
   **deleted** (key exists in main but not in branch)
5. Create preview monitors only for **added** and **changed**
6. Report all categories in the PR comment

```python
def diff_monitor_configs(branch_configs, main_configs):
    """Compare branch monitors against main, return categorized diff."""
    added, changed, deleted, unchanged = [], [], [], []
    for key, config in branch_configs.items():
        if key not in main_configs:
            added.append(config)
        elif is_meaningful_change(config, main_configs[key]):
            changed.append(config)
        else:
            unchanged.append(config)
    for key in main_configs:
        if key not in branch_configs:
            deleted.append(main_configs[key])
    return added, changed, deleted, unchanged

COSMETIC_FIELDS = {"name", "message", "tags", "priority"}

def is_meaningful_change(new_config, old_config):
    """Changes to query, thresholds, or behavioral options warrant a preview."""
    for key in set(new_config) | set(old_config):
        if key in COSMETIC_FIELDS:
            continue
        if new_config.get(key) != old_config.get(key):
            return True
    return False
```

### Workflow changes

The workflow auto-detects its PR context — no manual PR number input needed. It uses `on.pull_request` so the
workflow runs entirely from the PR branch, avoiding cross-branch compatibility issues when monitor code is refactored
(e.g. splitting `monitors.py` into a package). The sync job uses `gh pr diff` to check whether monitor files actually
changed before running the preview sync.

```yaml
on:
  push:
    branches: [main]
  pull_request:
    types: [opened, synchronize, reopened, closed]
  workflow_dispatch: {}

jobs:
  sync:
    runs-on: blacksmith-2vcpu-ubuntu-2404
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v6

      - name: Detect context
        id: context
        run: |
          if [ "${{ github.event_name }}" = "pull_request" ]; then
            echo "mode=preview" >> "$GITHUB_OUTPUT"
            echo "pr_number=${{ github.event.pull_request.number }}" >> "$GITHUB_OUTPUT"
          elif [ "${{ github.ref }}" = "refs/heads/main" ]; then
            echo "mode=production" >> "$GITHUB_OUTPUT"
          else
            echo "::error::Manual dispatch from non-main branch is not allowed."
            exit 1
          fi

      - name: Check if monitor files changed in PR
        if: steps.context.outputs.mode == 'preview'
        id: changed
        run: |
          DIFF=$(gh pr diff "${{ steps.context.outputs.pr_number }}" --name-only)
          if echo "$DIFF" | grep -qE "^devops/datadog/monitors(\.py$|/)"; then
            echo "monitors_changed=true" >> "$GITHUB_OUTPUT"
          else
            echo "monitors_changed=false" >> "$GITHUB_OUTPUT"
          fi

      - name: Sync Datadog monitors
        if: steps.context.outputs.mode == 'production' || steps.changed.outputs.monitors_changed == 'true'
        run: |
          if [ "${{ steps.context.outputs.mode }}" = "production" ]; then
            uv run python -m devops.datadog.cli monitors sync --prune yes
          else
            uv run python -m devops.datadog.cli monitors sync \
              --preview --pr "${{ steps.context.outputs.pr_number }}"
          fi
```

This ensures:
- **Push to main** → normal production sync
- **PR with monitor file changes** → automatic preview mode, diffing branch configs against live production monitors
- **Manual `workflow_dispatch`** → production sync (only from main)

### CLI changes (`devops/datadog/cli.py`)

Add `--preview` and `--pr` flags to the `monitors sync` command. When `--preview` is set:

1. Require `--pr` to be a positive integer; abort otherwise
2. Load monitor configs from branch and from main
3. Diff configs — identify added, changed, deleted, unchanged
4. For each added/changed config, create a preview copy:
   - Prefix name with `[Preview PR#N] `
   - Set priority to 5 (P5 / informational)
   - Add tags: `env:preview`, `pr:<number>`, `managed-by:code`
   - Mute the monitor (set `options.silenced: {"*": 0}`)
5. **List only monitors tagged `env:preview,pr:<number>`** when computing existing/stale monitors
6. Sync preview copies against that scoped list — prod monitors and other PRs' previews are invisible
7. Prune only monitors in that scoped list whose `monitor_key` no longer matches any changed config

### PR comment

After syncing previews, post (or update) a PR comment summarizing the diff:

```markdown
## 🔍 Datadog Monitor Preview

**3 monitors affected** by this PR:

### Added (1)
| Monitor | Preview Link |
|---------|-------------|
| Stuck Pending Jobs | [View in Datadog](https://app.datadoghq.com/monitors/12345) |

### Changed (1)
| Monitor | What Changed | Preview Link |
|---------|-------------|-------------|
| High Pending Queue | query | [View in Datadog](https://app.datadoghq.com/monitors/12346) |

### Would Be Deleted (1)
| Monitor | Production Link |
|---------|----------------|
| Old Stale Alert | [View in Datadog](https://app.datadoghq.com/monitors/12347) |

### Unchanged (5)
5 monitors have no meaningful changes and were not previewed.

---
*Preview monitors are muted (P5) and tagged `env:preview`. They will be cleaned up when this PR is closed.*
```

The comment is posted via `gh pr comment` or the GitHub API. On subsequent pushes, the existing comment is updated
(found by a marker like `<!-- datadog-preview-comment -->`) rather than posting duplicates.

### Cleanup

Preview monitors are cleaned up via two mechanisms:

**1. On PR close/merge (primary fast path):** The `cleanup-previews` job in the sync workflow triggers on
`pull_request` `closed` events and deletes all preview monitors scoped to that PR.

```yaml
  cleanup-previews:
    if: github.event.action == 'closed'
    runs-on: blacksmith-2vcpu-ubuntu-2404
    steps:
      - uses: actions/checkout@v6
      - name: Delete preview monitors for this PR
        run: |
          uv run python -m devops.datadog.cli monitors preview cleanup \
            --pr "${{ github.event.pull_request.number }}"
```

**2. Scheduled janitor (fallback):** A daily scheduled workflow catches any missed cleanups — PRs closed during GitHub
outages, missed webhooks, etc.

```yaml
on:
  schedule:
    - cron: "0 6 * * *"  # daily at 06:00 UTC

jobs:
  cleanup-previews:
    runs-on: blacksmith-2vcpu-ubuntu-2404
    steps:
      - uses: actions/checkout@v4
      - name: Clean up orphaned preview monitors
        run: uv run python -m devops.datadog.cli monitors preview cleanup-orphaned
```

The `cleanup-orphaned` command lists all monitors tagged `env:preview,managed-by:code`, extracts the PR number from
each monitor's `pr:<N>` tag, checks whether that PR is still open via the GitHub API, and deletes monitors
whose PR is closed or merged.

```python
def cleanup_preview_monitors(api_client, *, pr_number: int | None = None):
    """Delete preview monitors for a specific PR, or all orphaned previews."""
    if pr_number is not None:
        monitors = api_client.list_monitors(tags=f"env:preview,managed-by:code,pr:{pr_number}")
        for monitor in monitors:
            api_client.delete_monitor(monitor["id"])
    else:
        monitors = api_client.list_monitors(tags="env:preview,managed-by:code")
        for monitor in monitors:
            pr_tag = next((t for t in monitor["tags"] if t.startswith("pr:")), None)
            if pr_tag and not is_pr_open(pr_tag.split(":")[1]):
                api_client.delete_monitor(monitor["id"])
```

The main-branch sync does **not** blanket-delete all preview monitors. This preserves previews for other open PRs.

## Future Work

- **Dashboard previews:** If this pattern works well for monitors, apply the same approach to Datadog dashboards.
- **Pre-merge health check:** Run a check that preview monitors are passing before allowing merge, or warn in the PR
  comment: "these updated monitors are currently failing." This would catch broken queries before they hit production.
- **Parameterize env tag:** Done in #10611 — `get_all_monitor_configs(env=)` now accepts an env parameter instead of
  hardcoding `env:production`.

## Alternatives Considered

**Dry-run diff in PR comments only (no real monitors):** Much simpler — no real monitors created, just a text diff
posted as a PR comment. This is the safest minimal solution if the goal is "never touch prod from a PR." The tradeoff
is lower fidelity: you can't validate Datadog-side query parsing, threshold rendering, or grouped monitor behavior in
the UI. The PR comment is included in the current design regardless, so this is effectively a subset.
