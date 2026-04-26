"""Preview monitor transform and utilities.

Handles transforming production monitor configs into muted preview copies scoped to a specific PR, loading production
monitors for diffing, and formatting PR comments.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from devops.datadog.monitors.diff import MonitorDiff
from devops.datadog.monitors.monitor_model import MonitorOptions

if TYPE_CHECKING:
    from devops.datadog.monitors.client import DatadogMonitorsClient

DATADOG_MONITOR_URL = "https://app.datadoghq.com/monitors/{monitor_id}"
PREVIEW_COMMENT_MARKER = "<!-- datadog-preview-comment -->"


def make_preview_config(config: dict, *, pr_number: int) -> dict:
    """Transform a monitor config into a muted preview copy scoped to a PR."""
    preview: dict[str, Any] = {**config}

    preview["name"] = f"[Preview PR#{pr_number}] {config['name']}"
    preview["priority"] = None
    preview["draft_status"] = "draft"

    tags = [t for t in config.get("tags", []) if not t.startswith("env:")]
    tags.extend(["env:preview", f"pr:{pr_number}"])
    if "managed-by:code" not in tags:
        tags.append("managed-by:code")
    preview["tags"] = tags

    options = {**config.get("options", {})}
    options["silenced"] = {"*": 0}
    preview["options"] = options

    return preview


def get_preview_scope_tags(pr_number: int) -> str:
    """Return comma-separated tag filter for scoping API calls to a PR's previews."""
    return f"env:preview,pr:{pr_number}"


# Fields present in code-defined configs (from get_all_monitor_configs).
# The Datadog API returns many extra fields (id, created, modified, creator,
# overall_state, etc.) that must be stripped before diffing.
_CONFIG_FIELDS = frozenset({"id", "name", "type", "query", "message", "tags", "priority", "thresholds", "options"})
_KNOWN_OPTION_KEYS = frozenset(MonitorOptions.model_fields.keys())
_DEPRECATED_OPTION_KEYS = frozenset({"silenced", "new_host_delay"})


def load_production_monitors(client: DatadogMonitorsClient) -> list[dict]:
    """Load current production monitor configs from the Datadog API.

    Fetches all monitors tagged ``env:production,managed-by:code`` and
    normalizes them to the same field set as code-defined configs so that
    diffing doesn't report false changes from API-only fields.
    """
    raw = client.list_monitors(monitor_tags="env:production,managed-by:code")
    return [_normalize_api_monitor(m) for m in raw if m.get("type") != "synthetics alert"]


def _normalize_api_monitor(monitor: dict) -> dict[str, Any]:
    """Strip a Datadog API monitor response down to code-comparable fields."""
    normalized: dict[str, Any] = {k: monitor[k] for k in _CONFIG_FIELDS if k in monitor}
    # The API nests thresholds inside options — extract to top level to match code format
    if "options" in normalized:
        opts = dict(normalized["options"])
        if "thresholds" in opts and "thresholds" not in normalized:
            normalized["thresholds"] = opts.pop("thresholds")
        normalized["options"] = {
            k: v
            for k, v in opts.items()
            if k in _KNOWN_OPTION_KEYS and k not in _DEPRECATED_OPTION_KEYS and v is not None
        }
    return normalized


def format_preview_comment(
    diff: MonitorDiff,
    synced_monitors: list[dict],
) -> str:
    """Build a markdown PR comment summarizing the monitor diff."""
    synced_by_name = {m["name"]: m for m in synced_monitors}

    total_affected = len(diff.added) + len(diff.changed) + len(diff.deleted)
    lines = [
        PREVIEW_COMMENT_MARKER,
        "## Datadog Monitor Preview",
        "",
        f"**{total_affected} monitors affected** by this PR:",
        "",
    ]

    if diff.added:
        lines.append(f"### Added ({len(diff.added)})")
        lines.append("| Monitor | Preview Link |")
        lines.append("|---------|--------------|")
        for config in diff.added:
            synced = _find_synced(synced_by_name, config["name"])
            link = _monitor_link(synced)
            lines.append(f"| {config['name']} | {link} |")
        lines.append("")

    if diff.changed:
        lines.append(f"### Changed ({len(diff.changed)})")
        lines.append("| Monitor | What Changed | Preview Link |")
        lines.append("|---------|--------------|--------------|")
        for changed in diff.changed:
            fields = "\n\n".join(
                [f"**{field.field}**: {field.old_value} -> {field.new_value}" for field in changed.changed_fields]
            )
            synced = _find_synced(synced_by_name, changed.new_config["name"])
            link = _monitor_link(synced)
            lines.append(f"| {changed.new_config['name']} | {fields} | {link} |")
        lines.append("")

    if diff.deleted:
        lines.append(f"### Would Be Deleted ({len(diff.deleted)})")
        lines.append("| Monitor | Production Link |")
        lines.append("|---------|-----------------|")
        for config in diff.deleted:
            link = _monitor_link(config)
            lines.append(f"| {config['name']} | {link} |")
        lines.append("")

    if diff.unchanged:
        lines.append(f"### Unchanged ({len(diff.unchanged)})")
        lines.append(f"{len(diff.unchanged)} monitors have no meaningful changes and were not previewed.")
        lines.append("")

    lines.append("---")
    lines.append(
        "*Preview monitors are muted (draft) and tagged `env:preview`. They will be cleaned up when this PR is closed.*"
    )

    return "\n".join(lines)


def _find_synced(synced_by_name: dict[str, dict], original_name: str) -> dict | None:
    """Find a synced monitor by matching the exact original name suffix in the preview name."""
    # Preview names are "[Preview PR#N] {original_name}" — match on exact suffix
    # to avoid "Queue" matching "[Preview PR#1] Queue Depth".
    suffix = f"] {original_name}"
    for name, monitor in synced_by_name.items():
        if name.endswith(suffix):
            return monitor
    return None


def _monitor_link(synced: dict | None) -> str:
    if synced and synced.get("id"):
        url = DATADOG_MONITOR_URL.format(monitor_id=synced["id"])
        return f"[View in Datadog]({url})"
    return "*(pending sync)*"
