from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from datadog_api_client.v1.model.monitor import Monitor
from datadog_api_client.v1.model.monitor_options import MonitorOptions
from datadog_api_client.v1.model.monitor_thresholds import MonitorThresholds
from datadog_api_client.v1.model.monitor_type import MonitorType
from typer.testing import CliRunner

from devops.datadog.cli import app

runner = CliRunner()


def _make_sdk_monitor(id: int, name: str, tags: list[str] | None = None, **kwargs: Any) -> Monitor:
    monitor_kwargs: dict[str, Any] = dict(
        name=name,
        type=MonitorType("query alert"),
        query=kwargs.get("query", "avg:metric{*} > 1"),
        message=kwargs.get("message", "alert"),
        tags=tags or [],
    )
    if "priority" in kwargs:
        monitor_kwargs["priority"] = kwargs["priority"]
    if "thresholds" in kwargs:
        monitor_kwargs["options"] = MonitorOptions(
            thresholds=MonitorThresholds(**kwargs["thresholds"]),
            **kwargs.get("options", {}),
        )
    elif "options" in kwargs:
        monitor_kwargs["options"] = MonitorOptions(**kwargs["options"])
    m = Monitor(**monitor_kwargs)
    m._data_store["id"] = id
    return m


def _make_prod_monitor(id: int, config: dict) -> Monitor:
    """Build an SDK Monitor that matches a stub config after normalization."""
    return _make_sdk_monitor(
        id,
        config["name"],
        tags=config["tags"],
        query=config["query"],
        message=config.get("message", ""),
        priority=config.get("priority"),
        thresholds=config.get("thresholds", {}),
        options={k: v for k, v in config.get("options", {}).items() if k != "thresholds"},
    )


def _stub_configs() -> list[dict]:
    """Minimal monitor configs as returned by get_all_monitor_configs."""
    return [
        {
            "name": "CPU High",
            "type": "query alert",
            "query": "avg:cpu{*} > 90",
            "message": "alert",
            "tags": ["env:production", "managed-by:code", "team:infra", "monitor_key:cpu_high"],
            "priority": 2,
            "thresholds": {"critical": 90},
            "options": {"notify_no_data": False},
        },
        {
            "name": "Disk Full",
            "type": "query alert",
            "query": "avg:disk{*} > 95",
            "message": "alert",
            "tags": ["env:production", "managed-by:code", "team:infra", "monitor_key:disk_full"],
            "priority": 2,
            "thresholds": {"critical": 95},
            "options": {"notify_no_data": False},
        },
    ]


class TestProductionSync:
    """Tests for `monitors sync` (production mode)."""

    def test_dry_run_prints_configs_without_syncing(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --dry-run: prints what would be synced without calling create/update."""
        monitor_configs.return_value = _stub_configs()
        monitors_api.list_monitors.return_value = [
            _make_sdk_monitor(1, "CPU High", tags=["managed-by:code"]),
            _make_sdk_monitor(2, "Disk Full", tags=["managed-by:code"]),
        ]

        result = runner.invoke(app, ["monitors", "sync", "--dry-run"])

        assert result.exit_code == 0
        assert "Would sync 2 monitors" in result.output
        assert "CPU High" in result.output
        assert "Disk Full" in result.output
        monitors_api.create_monitor.assert_not_called()
        monitors_api.update_monitor.assert_not_called()

    def test_upserts_each_monitor(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --prune no: upserts every defined monitor to Datadog."""
        monitor_configs.return_value = _stub_configs()
        monitors_api.list_monitors.return_value = [
            _make_sdk_monitor(1, "CPU High", tags=["managed-by:code"]),
            _make_sdk_monitor(2, "Disk Full", tags=["managed-by:code"]),
        ]
        monitors_api.create_monitor.side_effect = [
            _make_sdk_monitor(10, "CPU High"),
            _make_sdk_monitor(11, "Disk Full"),
        ]

        result = runner.invoke(app, ["monitors", "sync", "--prune", "no"])

        assert result.exit_code == 0
        assert "Synced 2 monitors" in result.output
        assert "Synced:" in result.output

    def test_dry_run_shows_orphaned_monitors(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --dry-run --prune yes: lists managed monitors missing from code."""
        monitor_configs.return_value = _stub_configs()
        monitors_api.list_monitors.return_value = [
            _make_sdk_monitor(1, "CPU High", tags=["managed-by:code"]),
            _make_sdk_monitor(2, "Disk Full", tags=["managed-by:code"]),
            _make_sdk_monitor(99, "Old Monitor", tags=["managed-by:code"]),
        ]

        result = runner.invoke(app, ["monitors", "sync", "--dry-run", "--prune", "yes"])

        assert result.exit_code == 0
        assert "Managed monitors not present in code: 1" in result.output
        assert "[99] Old Monitor" in result.output
        assert "would delete" in result.output

    def test_prune_yes_deletes_orphans(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --prune yes: deletes managed monitors not defined in code."""
        monitor_configs.return_value = _stub_configs()
        synced = [
            _make_sdk_monitor(1, "CPU High", tags=["managed-by:code"]),
            _make_sdk_monitor(2, "Disk Full", tags=["managed-by:code"]),
        ]
        orphaned = _make_sdk_monitor(99, "Old Monitor", tags=["managed-by:code"])

        monitors_api.list_monitors.return_value = synced + [orphaned]
        monitors_api.update_monitor.side_effect = [
            _make_sdk_monitor(1, "CPU High"),
            _make_sdk_monitor(2, "Disk Full"),
        ]

        result = runner.invoke(app, ["monitors", "sync", "--prune", "yes"])

        assert result.exit_code == 0
        assert "Deleted: Old Monitor" in result.output
        monitors_api.delete_monitor.assert_called_with(99)

    def test_prune_no_skips_deletion(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --prune no: reports orphans but does not delete them."""
        monitor_configs.return_value = _stub_configs()
        monitors_api.list_monitors.return_value = [
            _make_sdk_monitor(1, "CPU High", tags=["managed-by:code"]),
            _make_sdk_monitor(2, "Disk Full", tags=["managed-by:code"]),
            _make_sdk_monitor(99, "Old Monitor", tags=["managed-by:code"]),
        ]
        monitors_api.update_monitor.side_effect = [
            _make_sdk_monitor(1, "CPU High"),
            _make_sdk_monitor(2, "Disk Full"),
        ]

        result = runner.invoke(app, ["monitors", "sync", "--prune", "no"])

        assert result.exit_code == 0
        assert "Skipped deletion" in result.output
        monitors_api.delete_monitor.assert_not_called()


class TestPreviewSync:
    """Tests for `monitors sync --preview --pr N`."""

    def test_requires_pr_flag(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --preview (no --pr): exits with error."""
        result = runner.invoke(app, ["monitors", "sync", "--preview"])

        assert result.exit_code == 1
        assert "--preview requires --pr" in result.output

    def test_dry_run(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --preview --pr 42 --dry-run: diffs against production, shows only new/changed previews."""
        prod_stubs = _stub_configs()
        branch_configs = _stub_configs()
        branch_configs.append(
            {
                "name": "New Monitor",
                "type": "query alert",
                "query": "avg:new{*} > 1",
                "message": "alert",
                "tags": ["env:production", "managed-by:code", "team:infra", "monitor_key:new_monitor"],
                "priority": 2,
                "thresholds": {"critical": 1},
                "options": {"notify_no_data": False},
            }
        )
        monitor_configs.return_value = branch_configs

        monitors_api.list_monitors.return_value = [
            _make_prod_monitor(1, prod_stubs[0]),
            _make_prod_monitor(2, prod_stubs[1]),
        ]

        result = runner.invoke(app, ["monitors", "sync", "--preview", "--pr", "42", "--dry-run"])

        assert result.exit_code == 0
        assert "1 added" in result.output
        assert "Would sync 1 preview monitors" in result.output
        assert "[Preview PR#42]" in result.output
        monitors_api.create_monitor.assert_not_called()

    def test_creates_preview_monitors(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --preview --pr 42: creates muted preview monitors for changed configs."""
        prod_stubs = _stub_configs()
        branch_configs = _stub_configs()
        branch_configs[0]["query"] = "avg:cpu{*} > 80"
        monitor_configs.return_value = branch_configs

        prod_monitors = [_make_prod_monitor(1, prod_stubs[0]), _make_prod_monitor(2, prod_stubs[1])]

        def list_monitors_side_effect(**kwargs: object) -> list[Monitor]:
            tag_filter = kwargs.get("monitor_tags", "")
            if tag_filter == "env:production,managed-by:code":
                return prod_monitors
            if "env:preview" in str(tag_filter):
                return []
            return []

        monitors_api.list_monitors.side_effect = list_monitors_side_effect
        monitors_api.create_monitor.return_value = _make_sdk_monitor(
            100, "[Preview PR#42] CPU High", tags=["env:preview", "pr:42"]
        )

        result = runner.invoke(app, ["monitors", "sync", "--preview", "--pr", "42"])

        assert result.exit_code == 0
        assert "1 changed" in result.output
        assert "Synced preview:" in result.output
        assert "Synced 1 preview monitors for PR #42" in result.output

    def test_prunes_stale_previews(self, monitor_configs: MagicMock, monitors_api: MagicMock) -> None:
        """monitors sync --preview --pr 42: deletes preview monitors no longer in the diff."""
        prod_stubs = _stub_configs()
        monitor_configs.return_value = _stub_configs()

        prod_monitors = [_make_prod_monitor(1, prod_stubs[0]), _make_prod_monitor(2, prod_stubs[1])]
        stale_preview = _make_sdk_monitor(200, "[Preview PR#42] Removed Monitor", tags=["env:preview", "pr:42"])

        def list_monitors_side_effect(**kwargs: object) -> list[Monitor]:
            tag_filter = kwargs.get("monitor_tags", "")
            if tag_filter == "env:production,managed-by:code":
                return prod_monitors
            if "env:preview" in str(tag_filter):
                return [stale_preview]
            return []

        monitors_api.list_monitors.side_effect = list_monitors_side_effect

        result = runner.invoke(app, ["monitors", "sync", "--preview", "--pr", "42"])

        assert result.exit_code == 0
        assert "Pruned stale preview: [Preview PR#42] Removed Monitor" in result.output
        monitors_api.delete_monitor.assert_called_with(200)
