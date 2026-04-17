from __future__ import annotations

import logging
from typing import Any

from datadog_api_client import ApiClient
from datadog_api_client.v1.api.monitors_api import MonitorsApi
from datadog_api_client.v1.model.monitor import Monitor
from datadog_api_client.v1.model.monitor_options import MonitorOptions
from datadog_api_client.v1.model.monitor_thresholds import MonitorThresholds
from datadog_api_client.v1.model.monitor_type import MonitorType
from datadog_api_client.v1.model.monitor_update_request import MonitorUpdateRequest

from devops.datadog.base_client import DatadogBaseClient

logger = logging.getLogger(__name__)


class DatadogMonitorsClient(DatadogBaseClient):
    """Client to interact with Datadog monitors API"""

    def list_monitors(self, name_filter: str | None = None, monitor_tags: str | None = None) -> list[dict[str, Any]]:
        with ApiClient(self._configuration) as api_client:
            api = MonitorsApi(api_client)
            kwargs: dict[str, Any] = {}
            if name_filter:
                kwargs["name"] = name_filter
            if monitor_tags:
                kwargs["monitor_tags"] = monitor_tags
            monitors = api.list_monitors(**kwargs)
            return [m.to_dict() for m in monitors]

    def get_monitor(self, monitor_id: int) -> dict[str, Any] | None:
        with ApiClient(self._configuration) as api_client:
            api = MonitorsApi(api_client)
            try:
                monitor = api.get_monitor(monitor_id)
                return monitor.to_dict()
            except Exception as e:
                logger.warning("Could not get monitor %s: %s", monitor_id, e)
                return None

    def create_monitor(self, config: dict[str, Any]) -> dict[str, Any]:
        with ApiClient(self._configuration) as api_client:
            api = MonitorsApi(api_client)
            monitor = api.create_monitor(body=self._build_monitor(config))
            logger.info("Created monitor: %s (id=%s)", monitor.name, monitor.id)
            return monitor.to_dict()

    def update_monitor(self, monitor_id: int, config: dict[str, Any]) -> dict[str, Any]:
        with ApiClient(self._configuration) as api_client:
            api = MonitorsApi(api_client)
            monitor = api.update_monitor(
                monitor_id=monitor_id,
                body=self._build_update_request(config),
            )
            logger.info("Updated monitor: %s (id=%s)", monitor.name, monitor.id)
            return monitor.to_dict()

    def find_monitor_by_name(self, name: str) -> dict[str, Any] | None:
        monitors = self.list_monitors(name_filter=name)
        for m in monitors:
            if m.get("name") == name:
                return m
        return None

    def delete_monitor(self, monitor_id: int) -> None:
        with ApiClient(self._configuration) as api_client:
            api = MonitorsApi(api_client)
            api.delete_monitor(monitor_id)
            logger.info("Deleted monitor: %s", monitor_id)

    def sync_monitor(self, config: dict[str, Any]) -> dict[str, Any]:
        name = config["name"]
        existing = self.find_monitor_by_name(name)
        if existing:
            logger.info("Monitor '%s' exists (id=%s), updating...", name, existing["id"])
            return self.update_monitor(existing["id"], config)
        else:
            logger.info("Monitor '%s' not found, creating...", name)
            return self.create_monitor(config)

    def _build_monitor(self, config: dict[str, Any]) -> Monitor:
        thresholds = MonitorThresholds(**config.get("thresholds", {}))
        options = MonitorOptions(
            thresholds=thresholds,
            **{k: v for k, v in config.get("options", {}).items() if k != "thresholds"},
        )
        kwargs: dict[str, Any] = dict(
            name=config["name"],
            type=MonitorType(config["type"]),
            query=config["query"],
            message=config.get("message", ""),
            tags=config.get("tags", []),
            priority=config.get("priority"),
            options=options,
        )
        if "draft_status" in config:
            from datadog_api_client.v1.model.monitor_draft_status import MonitorDraftStatus  # noqa: PLC0415

            kwargs["draft_status"] = MonitorDraftStatus(config["draft_status"])
        return Monitor(**kwargs)

    def _build_update_request(self, config: dict[str, Any]) -> MonitorUpdateRequest:
        thresholds = MonitorThresholds(**config.get("thresholds", {}))
        options = MonitorOptions(
            thresholds=thresholds,
            **{k: v for k, v in config.get("options", {}).items() if k != "thresholds"},
        )
        kwargs: dict[str, Any] = dict(
            name=config["name"],
            type=MonitorType(config["type"]),
            query=config["query"],
            message=config.get("message", ""),
            tags=config.get("tags", []),
            priority=config.get("priority"),
            options=options,
        )
        if "draft_status" in config:
            from datadog_api_client.v1.model.monitor_draft_status import MonitorDraftStatus  # noqa: PLC0415

            kwargs["draft_status"] = MonitorDraftStatus(config["draft_status"])
        return MonitorUpdateRequest(**kwargs)
