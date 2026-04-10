"""Pydantic model for Datadog monitor definitions."""

from __future__ import annotations

import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from devops.datadog.status_page import StatusPageMapping

# Shared webhook constants — single source of truth for all monitor submodules.
WEBHOOK_DISCORD = "@webhook-Discord"
WEBHOOK_ONCALL = "@oncall-on-call"
WEBHOOK_ALERTS = f"{WEBHOOK_DISCORD} {WEBHOOK_ONCALL}"


class MonitorType(str, Enum):
    QUERY_ALERT = "query alert"
    LOG_ALERT = "log alert"
    SERVICE_CHECK = "service check"


class MonitorOptions(BaseModel):
    notify_no_data: bool = False
    renotify_interval: int | None = None
    evaluation_delay: int | None = None
    include_tags: bool | None = None
    new_group_delay: int | None = None
    new_host_delay: int | None = None
    require_full_window: bool | None = None
    notify_audit: bool | None = None
    no_data_timeframe: int | None = None
    silenced: dict[str, int] | None = None

    model_config = {"extra": "forbid"}


class Monitor(BaseModel):
    name: str
    type: MonitorType
    query: str
    message: str = ""
    tags: list[str] = Field(default_factory=list)
    priority: int = 3
    thresholds: dict[str, float | int] = Field(default_factory=dict)
    options: MonitorOptions = Field(default_factory=MonitorOptions)
    status_page: StatusPageMapping | None = None

    model_config = {"extra": "forbid"}

    def to_dict(self, env: str = "production") -> dict[str, Any]:
        """Convert to the dict format expected by monitors_client.

        Injects standard tags (env, managed-by:code, team:infra, monitor_key)
        so individual monitor definitions don't need to repeat them.
        """
        tags = list(self.tags)
        # Strip any existing env: tags and inject the requested one
        tags = [t for t in tags if not t.startswith("env:")]
        for tag in [f"env:{env}", "managed-by:code", "team:infra"]:
            if tag not in tags:
                tags.insert(0, tag)
        monitor_key = monitor_key_tag_for_name(self.name)
        if monitor_key not in tags:
            tags.append(monitor_key)

        message = self.message
        if self.status_page:
            handle = self.status_page.workflow_handle()
            if handle not in message:
                message = f"{message}\n\n{handle}".strip() if message else handle

        return {
            "name": self.name,
            "type": self.type.value,
            "query": self.query,
            "message": message,
            "tags": tags,
            "priority": self.priority,
            "thresholds": dict(self.thresholds),
            "options": self.options.model_dump(exclude_none=True),
        }


def monitor_key_tag_for_name(monitor_name: str) -> str:
    """Generate a stable monitor_key tag from a monitor name."""
    monitor_name_without_templates = re.sub(r"\{\{[^}]+\}\}", "", monitor_name)
    normalized_name = re.sub(r"[^a-z0-9]+", "_", monitor_name_without_templates.lower()).strip("_")
    return f"monitor_key:{normalized_name}"
