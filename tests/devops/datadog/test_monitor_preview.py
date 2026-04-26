from __future__ import annotations

from devops.datadog.monitors.diff import MonitorChanged, MonitorChangedField, MonitorDiff
from devops.datadog.monitors.preview import (
    PREVIEW_COMMENT_MARKER,
    _find_synced,
    _normalize_api_monitor,
    format_preview_comment,
    get_preview_scope_tags,
    make_preview_config,
)


def _make_config(name: str = "Test Monitor", **overrides: object) -> dict:
    config = {
        "name": name,
        "type": "query alert",
        "query": "avg:metric{*} > 1",
        "message": "alert",
        "tags": ["env:production", "team:infra", "managed-by:code", f"monitor_key:{name.lower().replace(' ', '_')}"],
        "priority": 2,
        "thresholds": {"critical": 1},
        "options": {"notify_no_data": False},
    }
    config.update(overrides)
    return config


def test_make_preview_config_sets_name_prefix() -> None:
    config = _make_config("My Monitor")
    preview = make_preview_config(config, pr_number=42)
    assert preview["name"] == "[Preview PR#42] My Monitor"


def test_make_preview_config_sets_draft_status() -> None:
    config = _make_config()
    preview = make_preview_config(config, pr_number=1)
    assert preview["priority"] is None
    assert preview["draft_status"] == "draft"


def test_make_preview_config_replaces_env_tag() -> None:
    config = _make_config()
    preview = make_preview_config(config, pr_number=1)
    assert "env:preview" in preview["tags"]
    assert "env:production" not in preview["tags"]


def test_make_preview_config_adds_pr_tag() -> None:
    config = _make_config()
    preview = make_preview_config(config, pr_number=42)
    assert "pr:42" in preview["tags"]


def test_make_preview_config_mutes_monitor() -> None:
    config = _make_config()
    preview = make_preview_config(config, pr_number=1)
    assert preview["options"]["silenced"] == {"*": 0}


def test_make_preview_config_preserves_monitor_key_tag() -> None:
    config = _make_config("My Monitor")
    preview = make_preview_config(config, pr_number=1)
    assert "monitor_key:my_monitor" in preview["tags"]


def test_make_preview_config_preserves_other_tags() -> None:
    config = _make_config()
    preview = make_preview_config(config, pr_number=1)
    assert "team:infra" in preview["tags"]
    assert "managed-by:code" in preview["tags"]


def test_make_preview_config_does_not_mutate_original() -> None:
    config = _make_config()
    original_tags = list(config["tags"])
    original_options = dict(config["options"])
    make_preview_config(config, pr_number=1)
    assert config["tags"] == original_tags
    assert config["options"] == original_options
    assert config["priority"] == 2


def test_preview_scope_tags_format() -> None:
    assert get_preview_scope_tags(42) == "env:preview,pr:42"
    assert get_preview_scope_tags(1) == "env:preview,pr:1"


def test_find_synced_exact_suffix_match() -> None:
    """Verify overlapping names like 'Queue' vs 'Queue Depth' match correctly."""
    synced_by_name = {
        "[Preview PR#1] Queue Depth": {"name": "[Preview PR#1] Queue Depth", "id": 1},
        "[Preview PR#1] Queue": {"name": "[Preview PR#1] Queue", "id": 2},
    }
    # "Queue" should match "[Preview PR#1] Queue", not "Queue Depth"
    result = _find_synced(synced_by_name, "Queue")
    assert result is not None
    assert result["id"] == 2

    result = _find_synced(synced_by_name, "Queue Depth")
    assert result is not None
    assert result["id"] == 1


def test_format_preview_comment_includes_marker() -> None:
    diff = MonitorDiff(added=[], changed=[], deleted=[], unchanged=[])
    comment = format_preview_comment(diff, [])
    assert PREVIEW_COMMENT_MARKER in comment


def test_format_preview_comment_shows_added() -> None:
    config = _make_config("New Monitor")
    diff = MonitorDiff(added=[config], changed=[], deleted=[], unchanged=[])
    synced = [{"name": "[Preview PR#1] New Monitor", "id": 12345}]
    comment = format_preview_comment(diff, synced)
    assert "### Added (1)" in comment
    assert "New Monitor" in comment
    assert "12345" in comment


def test_format_preview_comment_shows_changed() -> None:
    old = _make_config("Monitor A", query="old")
    new = _make_config("Monitor A", query="new")
    changed = MonitorChanged(
        old_config=old,
        new_config=new,
        changed_fields=[MonitorChangedField(field="query", old_value="old", new_value="new")],
    )
    diff = MonitorDiff(added=[], changed=[changed], deleted=[], unchanged=[])
    synced = [{"name": "[Preview PR#1] Monitor A", "id": 99}]
    comment = format_preview_comment(diff, synced)
    assert "### Changed (1)" in comment
    assert "query" in comment


def test_format_preview_comment_shows_deleted_with_production_link() -> None:
    config = _make_config("Old Monitor", id=77777)
    diff = MonitorDiff(added=[], changed=[], deleted=[config], unchanged=[])
    comment = format_preview_comment(diff, [])
    assert "### Would Be Deleted (1)" in comment
    assert "Old Monitor" in comment
    assert "Production Link" in comment
    assert "77777" in comment


def test_format_preview_comment_shows_deleted_without_production_link() -> None:
    config = _make_config("Old Monitor")
    diff = MonitorDiff(added=[], changed=[], deleted=[config], unchanged=[])
    comment = format_preview_comment(diff, [])
    assert "### Would Be Deleted (1)" in comment
    assert "Old Monitor" in comment
    assert "pending sync" in comment


def test_format_preview_comment_shows_unchanged_count() -> None:
    configs = [_make_config(f"Monitor {i}") for i in range(5)]
    diff = MonitorDiff(added=[], changed=[], deleted=[], unchanged=configs)
    comment = format_preview_comment(diff, [])
    assert "5 monitors" in comment


def test_normalize_api_monitor_strips_extra_fields() -> None:
    api_response = {
        "name": "My Monitor",
        "type": "query alert",
        "query": "avg:metric{*} > 1",
        "message": "alert",
        "tags": ["env:production", "managed-by:code"],
        "priority": 2,
        "options": {
            "notify_no_data": False,
            "thresholds": {"critical": 1},
            "silenced": {},
            "groupby_simple_monitor": True,
            "new_host_delay": 300,
        },
        # API-only fields that should be stripped
        "id": 12345,
        "created": "2026-01-01T00:00:00Z",
        "modified": "2026-01-02T00:00:00Z",
        "creator": {"name": "bot"},
        "overall_state": "OK",
        "multi": False,
    }
    normalized = _normalize_api_monitor(api_response)
    assert normalized["id"] == 12345
    assert "created" not in normalized
    assert "modified" not in normalized
    assert "creator" not in normalized
    assert "overall_state" not in normalized
    assert normalized["name"] == "My Monitor"
    assert normalized["thresholds"] == {"critical": 1}
    assert "silenced" not in normalized["options"]
    assert "thresholds" not in normalized["options"]
    assert "groupby_simple_monitor" not in normalized["options"]
    assert "new_host_delay" not in normalized["options"]


def test_normalize_api_monitor_extracts_thresholds_from_options() -> None:
    api_response = {
        "name": "Test",
        "type": "query alert",
        "query": "avg:m{*} > 1",
        "tags": [],
        "options": {"thresholds": {"critical": 5, "warning": 3}},
    }
    normalized = _normalize_api_monitor(api_response)
    assert normalized["thresholds"] == {"critical": 5, "warning": 3}
    assert "thresholds" not in normalized["options"]
