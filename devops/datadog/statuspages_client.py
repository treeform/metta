"""Client for Datadog Status Pages API (v2).

The datadog_api_client SDK has no Status Pages module, so this uses raw HTTP.
Used for discovering page and component IDs via the CLI.
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from devops.datadog.base_client import DatadogBaseClient

logger = logging.getLogger(__name__)


class DatadogStatusPagesClient(DatadogBaseClient):
    """Raw HTTP client for Datadog Status Pages API v2."""

    def __init__(self):
        super().__init__()
        site = self._configuration.server_variables.get("site", "datadoghq.com")
        self._base_url = f"https://api.{site}/api/v2/statuspages"
        self._session = requests.Session()
        self._session.headers.update(
            {
                "DD-API-KEY": self._configuration.api_key["apiKeyAuth"],
                "DD-APPLICATION-KEY": self._configuration.api_key["appKeyAuth"],
                "Content-Type": "application/json",
            }
        )

    def list_pages(self) -> list[dict[str, Any]]:
        """List all status pages. Returns the raw 'data' array from the API."""
        response = self._session.get(self._base_url)
        response.raise_for_status()
        return response.json().get("data", [])

    def get_page(self, page_id: str) -> dict[str, Any]:
        """Get a single status page with its components."""
        response = self._session.get(f"{self._base_url}/{page_id}")
        response.raise_for_status()
        return response.json().get("data", {})
