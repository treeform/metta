from __future__ import annotations

from devops.datadog.monitors.diff import (
    MonitorDiff,
    changed_fields,
    diff_monitor_configs,
    is_meaningful_change,
)


def _make_config(name: str, query: str = "avg:metric{*} > 1", **overrides: object) -> dict:
    config = {
        "name": name,
        "type": "query alert",
        "query": query,
        "message": "alert",
        "tags": [f"monitor_key:{name.lower().replace(' ', '_')}"],
        "priority": 2,
        "thresholds": {"critical": 1},
        "options": {"notify_no_data": False},
    }
    config.update(overrides)
    return config


def test_diff_identifies_added_monitors() -> None:
    branch = [_make_config("A"), _make_config("B")]
    main = [_make_config("A")]
    diff = diff_monitor_configs(branch, main)
    assert len(diff.added) == 1
    assert diff.added[0]["name"] == "B"


def test_diff_identifies_deleted_monitors() -> None:
    branch = [_make_config("A")]
    main = [_make_config("A"), _make_config("B")]
    diff = diff_monitor_configs(branch, main)
    assert len(diff.deleted) == 1
    assert diff.deleted[0]["name"] == "B"


def test_diff_identifies_changed_monitors() -> None:
    branch = [_make_config("A", query="avg:metric{*} > 5")]
    main = [_make_config("A", query="avg:metric{*} > 1")]
    diff = diff_monitor_configs(branch, main)
    assert len(diff.changed) == 1
    changed = diff.changed[0]
    assert changed.new_config["name"] == "A"
    assert changed.old_config["query"] == "avg:metric{*} > 1"
    assert changed.new_config["query"] == "avg:metric{*} > 5"
    assert len(diff.unchanged) == 0


def test_diff_identifies_unchanged_monitors() -> None:
    config = _make_config("A")
    diff = diff_monitor_configs([config], [config])
    assert len(diff.unchanged) == 1
    assert len(diff.added) == 0
    assert len(diff.changed) == 0
    assert len(diff.deleted) == 0


def test_cosmetic_changes_ignored() -> None:
    branch = _make_config("A", priority=3)
    branch["tags"] = ["monitor_key:a", "extra:tag"]
    main = _make_config("A", priority=2)
    diff = diff_monitor_configs([branch], [main])
    assert len(diff.unchanged) == 1
    assert len(diff.changed) == 0


def test_is_meaningful_change_detects_query_diff() -> None:
    assert is_meaningful_change(
        _make_config("A", query="new"),
        _make_config("A", query="old"),
    )


def test_is_meaningful_change_detects_threshold_diff() -> None:
    assert is_meaningful_change(
        _make_config("A", thresholds={"critical": 5}),
        _make_config("A", thresholds={"critical": 1}),
    )


def test_is_meaningful_change_detects_option_diff() -> None:
    assert is_meaningful_change(
        _make_config("A", options={"notify_no_data": True}),
        _make_config("A", options={"notify_no_data": False}),
    )


def test_is_meaningful_change_ignores_name_diff() -> None:
    a = _make_config("A")
    b = {**a, "name": "A Renamed"}
    assert not is_meaningful_change(a, b)


def test_is_meaningful_change_detects_message_diff() -> None:
    assert is_meaningful_change(
        _make_config("A", message="new"),
        _make_config("A", message="old"),
    )


def test_is_meaningful_change_ignores_tag_diff() -> None:
    a = _make_config("A")
    b = {**a, "tags": ["different:tag"]}
    assert not is_meaningful_change(a, b)


def test_is_meaningful_change_ignores_priority_diff() -> None:
    a = _make_config("A")
    b = {**a, "priority": 5}
    assert not is_meaningful_change(a, b)


def test_changed_fields_returns_field_names() -> None:
    a = _make_config("A", query="old", thresholds={"critical": 1})
    b = _make_config("A", query="new", thresholds={"critical": 5})
    fields = changed_fields(a, b)
    field_names = [f.field for f in fields]
    assert "query" in field_names
    assert "thresholds" in field_names
    assert "name" not in field_names


def test_diff_empty_lists() -> None:
    diff = diff_monitor_configs([], [])
    assert diff == MonitorDiff(added=[], changed=[], deleted=[], unchanged=[])


def test_diff_all_new() -> None:
    branch = [_make_config("A"), _make_config("B")]
    diff = diff_monitor_configs(branch, [])
    assert len(diff.added) == 2
    assert len(diff.deleted) == 0


def test_is_meaningful_change_detects_option_removed() -> None:
    old = _make_config("A", options={"notify_no_data": False, "renotify_interval": 60})
    new = _make_config("A", options={"notify_no_data": False})
    assert is_meaningful_change(new, old)


def test_diff_all_deleted() -> None:
    main = [_make_config("A"), _make_config("B")]
    diff = diff_monitor_configs([], main)
    assert len(diff.deleted) == 2
    assert len(diff.added) == 0
