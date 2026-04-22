"""Pydantic model for Datadog monitor definitions."""

from __future__ import annotations

import re
from enum import Enum
from typing import Any

from datadog_api_client.v1.model.monitor import Monitor
from datadog_api_client.v1.model.monitor_options import (
    MonitorOptions as DatadogMonitorOptions,
)
from datadog_api_client.v1.model.monitor_thresholds import MonitorThresholds
from datadog_api_client.v1.model.monitor_type import MonitorType as DatadogMonitorType
from pydantic import BaseModel, Field

from devops.datadog.status_page import StatusPageMapping

# Shared webhook constants — single source of truth for all monitor submodules.
WEBHOOK_ONCALL = "@oncall-on-call"
WEBHOOK_DISCORD = (
    "{{#is_alert}}\n@webhook-Discord-alert\n{{/is_alert}}\n"
    "{{#is_recovery}}\n@webhook-Discord-alert-recovery\n{{/is_recovery}}"
)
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


class MonitorSpec(BaseModel):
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

    def _resolved_tags(self, env: str) -> list[str]:
        tags = [t for t in self.tags if not t.startswith("env:")]
        for tag in [f"env:{env}", "managed-by:code", "team:infra"]:
            if tag not in tags:
                tags.insert(0, tag)
        key = monitor_key_tag_for_name(self.name)
        if key not in tags:
            tags.append(key)
        return tags

    def _resolved_message(self) -> str:
        message = self.message
        if self.status_page:
            handle = self.status_page.workflow_handle()
            if handle not in message:
                message = f"{message}\n\n{handle}".strip() if message else handle
        return message

    def to_datadog_monitor(self, env: str = "production") -> Monitor:
        thresholds = MonitorThresholds(**self.thresholds)
        options = DatadogMonitorOptions(
            thresholds=thresholds,
            **self.options.model_dump(exclude_none=True),
        )
        return Monitor(
            name=self.name,
            type=DatadogMonitorType(self.type.value),
            query=self.query,
            message=self._resolved_message(),
            tags=self._resolved_tags(env),
            priority=self.priority,
            options=options,
        )

    def to_dict(self, env: str = "production") -> dict[str, Any]:
        d = self.to_datadog_monitor(env=env).to_dict()
        # The SDK nests thresholds inside options; extract to top level to
        # match the format that diff/preview/CLI code expects.
        opts = d.get("options", {})
        if "thresholds" in opts:
            d.setdefault("thresholds", opts.pop("thresholds"))
        d.setdefault("message", "")
        return d


def monitor_key_tag_for_name(monitor_name: str) -> str:
    """Generate a stable monitor_key tag from a monitor name."""
    monitor_name_without_templates = re.sub(r"\{\{[^}]+\}\}", "", monitor_name)
    normalized_name = re.sub(r"[^a-z0-9]+", "_", monitor_name_without_templates.lower()).strip("_")
    return f"monitor_key:{normalized_name}"
