from __future__ import annotations

from devops.datadog.monitors.monitor_model import MonitorSpec, MonitorType
from devops.datadog.status_page import StatusPageMapping


def _make_monitor(name: str = "Test Monitor", **overrides: object) -> MonitorSpec:
    defaults: dict = {
        "name": name,
        "type": MonitorType.QUERY_ALERT,
        "query": "avg:metric{*} > 1",
    }
    defaults.update(overrides)
    return MonitorSpec(**defaults)


def test_to_dict_injects_workflow_handle_into_message() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    monitor = _make_monitor(
        message="Something is broken\n\n@webhook-Discord",
        status_page=mapping,
    )
    d = monitor.to_dict()
    assert '@workflow-monitor-status-page-automation(pageId="p1",componentId="c1")' in d["message"]
    assert d["message"].startswith("Something is broken")


def test_to_dict_injects_handle_into_empty_message() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    monitor = _make_monitor(message="", status_page=mapping)
    d = monitor.to_dict()
    assert d["message"] == '@workflow-monitor-status-page-automation(pageId="p1",componentId="c1")'


def test_to_dict_no_handle_when_status_page_is_none() -> None:
    monitor = _make_monitor(message="alert msg")
    d = monitor.to_dict()
    assert d["message"] == "alert msg"


def test_to_dict_does_not_duplicate_handle() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    handle = mapping.workflow_handle()
    monitor = _make_monitor(message=f"alert\n\n{handle}", status_page=mapping)
    d = monitor.to_dict()
    assert d["message"].count("@workflow-monitor-status-page-automation") == 1


def test_to_dict_preserves_existing_webhooks_with_handle() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    monitor = _make_monitor(
        message="alert\n\n@webhook-Discord @oncall-on-call",
        status_page=mapping,
    )
    d = monitor.to_dict()
    assert "@webhook-Discord" in d["message"]
    assert "@oncall-on-call" in d["message"]
    assert "@workflow-monitor-status-page-automation" in d["message"]
