from __future__ import annotations

from unittest.mock import MagicMock

from datadog_api_client.v1.model.monitor import Monitor
from datadog_api_client.v1.model.monitor_type import MonitorType
from typer.testing import CliRunner

from devops.datadog.cli import app

runner = CliRunner()


def _make_sdk_monitor(id: int, name: str, tags: list[str] | None = None) -> Monitor:
    m = Monitor(
        name=name,
        type=MonitorType("query alert"),
        query="avg:metric{*} > 1",
        message="alert",
        tags=tags or [],
    )
    m._data_store["id"] = id
    return m


def test_monitors_list_basic(monitors_api: MagicMock) -> None:
    """monitors list: displays all monitors with id and name."""
    monitors_api.list_monitors.return_value = [
        _make_sdk_monitor(1, "CPU High"),
        _make_sdk_monitor(2, "Disk Full"),
    ]

    result = runner.invoke(app, ["monitors", "list"])

    assert result.exit_code == 0
    assert "Found 2 monitors" in result.output
    assert "[1] CPU High" in result.output
    assert "[2] Disk Full" in result.output
    monitors_api.list_monitors.assert_called_once_with()


def test_monitors_list_managed_only(monitors_api: MagicMock) -> None:
    """monitors list --managed: filters by managed-by:code tag."""
    monitors_api.list_monitors.return_value = [
        _make_sdk_monitor(1, "Managed Monitor", tags=["managed-by:code"]),
    ]

    result = runner.invoke(app, ["monitors", "list", "--managed"])

    assert result.exit_code == 0
    assert "[1] Managed Monitor" in result.output
    monitors_api.list_monitors.assert_called_once_with(monitor_tags="managed-by:code")


def test_monitors_list_name_filter(monitors_api: MagicMock) -> None:
    """monitors list --name CPU: passes name filter to the API."""
    monitors_api.list_monitors.return_value = [
        _make_sdk_monitor(5, "CPU High"),
    ]

    result = runner.invoke(app, ["monitors", "list", "--name", "CPU"])

    assert result.exit_code == 0
    assert "[5] CPU High" in result.output
    monitors_api.list_monitors.assert_called_once_with(name="CPU")


def test_monitors_list_empty(monitors_api: MagicMock) -> None:
    """monitors list: handles zero results gracefully."""
    monitors_api.list_monitors.return_value = []

    result = runner.invoke(app, ["monitors", "list"])

    assert result.exit_code == 0
    assert "Found 0 monitors" in result.output
