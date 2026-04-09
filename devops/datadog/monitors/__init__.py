"""Datadog monitor definitions as code.

To sync monitors: uv run python -m devops.datadog.cli monitors sync
To preview:       uv run python -m devops.datadog.cli monitors sync --dry-run

Monitor definitions are grouped by domain in submodules (k8s, tournament,
observatory, stable). Each submodule exposes get_monitors() -> list[Monitor].
"""

from __future__ import annotations

from devops.datadog.monitors import k8s, observatory, stable, tournament
from devops.datadog.monitors.monitor_model import WEBHOOK_ALERTS, Monitor, monitor_key_tag_for_name

_MONITOR_MODULES = [k8s, observatory, tournament, stable]


def get_all_monitor_configs(env: str = "production") -> list[dict]:
    """Collect all monitor definitions and return as dicts for the API client."""
    return [monitor.to_dict(env=env) for module in _MONITOR_MODULES for monitor in module.get_monitors()]


__all__ = [
    "Monitor",
    "WEBHOOK_ALERTS",
    "get_all_monitor_configs",
    "monitor_key_tag_for_name",
]
