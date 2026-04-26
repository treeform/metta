"""Diffing logic for Datadog monitor configs.

Compares branch monitor configs against main to identify added, changed, deleted, and unchanged monitors. Used by the
preview system to only create preview monitors for meaningful changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from devops.datadog.monitors import monitor_key_tag_for_name

# Fields that do NOT affect when or how a monitor fires.
# Changes to these are cosmetic and don't warrant a preview.
COSMETIC_FIELDS = frozenset({"id", "name", "tags", "priority", "draft_status"})


@dataclass(frozen=True)
class MonitorChangedField:
    field: str
    old_value: Any
    new_value: Any


@dataclass(frozen=True)
class MonitorChanged:
    old_config: dict
    new_config: dict
    changed_fields: list[MonitorChangedField]


@dataclass(frozen=True)
class MonitorDiff:
    added: list[dict]
    changed: list[MonitorChanged]
    deleted: list[dict]
    unchanged: list[dict]


def monitor_key(config: dict) -> str:
    """Extract the monitor_key value from a config's tags."""
    for tag in config.get("tags", []):
        if tag.startswith("monitor_key:"):
            return tag
    return monitor_key_tag_for_name(config["name"])


def configs_by_key(configs: list[dict]) -> dict[str, dict]:
    return {monitor_key(c): c for c in configs}


def is_meaningful_change(new_config: dict, old_config: dict) -> bool:
    """Return True if non-cosmetic fields differ between two configs."""
    all_keys = set(new_config) | set(old_config)
    for key in all_keys:
        if key in COSMETIC_FIELDS:
            continue
        if key == "options":
            old_opts = old_config.get(key, {})
            new_opts = new_config.get(key, {})
            for k in set(old_opts) | set(new_opts):
                if old_opts.get(k) != new_opts.get(k):
                    return True
        else:
            if new_config.get(key) != old_config.get(key):
                return True
    return False


def changed_fields(new_config: dict, old_config: dict) -> list[MonitorChangedField]:
    """Return sorted list of non-cosmetic field names that differ."""
    result: list[MonitorChangedField] = []
    for key in sorted(set(new_config) | set(old_config)):
        if key in COSMETIC_FIELDS:
            continue
        if key == "options":
            old_opts = old_config.get(key, {})
            new_opts = new_config.get(key, {})
            for k in sorted(set(old_opts) | set(new_opts)):
                if old_opts.get(k) != new_opts.get(k):
                    result.append(
                        MonitorChangedField(
                            field=f"options.{k}",
                            old_value=old_opts.get(k),
                            new_value=new_opts.get(k),
                        )
                    )
        else:
            if new_config.get(key) != old_config.get(key):
                result.append(
                    MonitorChangedField(
                        field=key,
                        old_value=old_config.get(key),
                        new_value=new_config.get(key),
                    )
                )
    return result


def diff_monitor_configs(
    branch_configs: list[dict],
    main_configs: list[dict],
) -> MonitorDiff:
    """Compare branch monitor configs against main, returning a categorized diff."""
    branch_by_key = configs_by_key(branch_configs)
    main_by_key = configs_by_key(main_configs)

    added: list[dict] = []
    changed: list[MonitorChanged] = []
    deleted: list[dict] = []
    unchanged: list[dict] = []

    for key, config in branch_by_key.items():
        if key not in main_by_key:
            added.append(config)
        elif is_meaningful_change(config, main_by_key[key]):
            changed.append(
                MonitorChanged(
                    old_config=main_by_key[key],
                    new_config=config,
                    changed_fields=changed_fields(config, main_by_key[key]),
                )
            )
        else:
            unchanged.append(config)

    for key, config in main_by_key.items():
        if key not in branch_by_key:
            deleted.append(config)

    return MonitorDiff(added=added, changed=changed, deleted=deleted, unchanged=unchanged)
