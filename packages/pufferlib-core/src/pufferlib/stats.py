"""Shared metric-key helpers for environment statistics."""

from collections.abc import Mapping
from typing import TypeVar

StatValue = TypeVar("StatValue")


def environment_stat_key(raw_key: str) -> str:
    if "/" not in raw_key:
        return f"environment/{raw_key}"
    namespace, metric = raw_key.split("/", 1)
    return f"env_{namespace}/{metric}"


def environment_stats_from_rollout_stats(stats: Mapping[str, StatValue]) -> dict[str, StatValue]:
    return {environment_stat_key(key): value for key, value in stats.items()}
