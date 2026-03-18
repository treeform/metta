"""Pluggable sources of checkpoint URIs for the policy pool curriculum."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx
from pydantic import Field

from metta.common.util.constants import PROD_STATS_SERVER_URI
from mettagrid.base_config import Config

logger = logging.getLogger(__name__)


class PoolSource(Config, ABC):
    """Pluggable source of checkpoint URIs for the policy pool."""

    @abstractmethod
    def fetch(self, context: Any) -> list[str]:
        """Return checkpoint URIs available from this source.

        Called each epoch. Deduplication is handled by the pool.
        """
        ...


class LeaderboardSource(PoolSource):
    """Fetches top-N policies from the public tournament leaderboard.

    Only queries the leaderboard API (simple GET) for policy names/versions.
    Returns metta:// URIs -- actual download, caching, and loading is handled
    by policy_spec_from_uri() in mettagrid when the policy is applied.
    """

    season: str
    top_n: int = Field(default=10, ge=1)
    stats_server_uri: str = Field(default=PROD_STATS_SERVER_URI)
    refresh_interval: int = Field(default=50, ge=1, description="Re-fetch leaderboard every N epochs")

    def fetch(self, context: Any) -> list[str]:
        epoch = getattr(context, "epoch", 0)
        if epoch % self.refresh_interval != 0:
            return []
        response = httpx.get(f"{self.stats_server_uri}/tournament/seasons/{self.season}/leaderboard")
        response.raise_for_status()
        entries = response.json()[: self.top_n]
        uris = []
        for e in entries:
            policy = e.get("policy", {})
            name = policy.get("name")
            version = policy.get("version")
            if name and version:
                uris.append(f"metta://policy/{name}:v{version}")
        return uris


class TrainingRunSource(PoolSource):
    """Grows pool from a source policy's checkpoints during training.

    Reads from context.latest_policy_uris[source_policy].
    """

    source_policy: str

    def fetch(self, context: Any) -> list[str]:
        latest_uris = getattr(context, "latest_policy_uris", {})
        latest = latest_uris.get(self.source_policy)
        return [latest] if latest else []


class LocalDirectorySource(PoolSource):
    """Scans a local directory for checkpoint subdirectories.

    Expects format: {directory}/{name}/weights.safetensors
    """

    directory: str

    def fetch(self, context: Any) -> list[str]:
        path = Path(self.directory).expanduser()
        if not path.is_dir():
            return []
        uris = []
        for d in sorted(path.iterdir()):
            if d.is_dir() and (d / "weights.safetensors").exists():
                uris.append(f"file://{d}")
        return uris
