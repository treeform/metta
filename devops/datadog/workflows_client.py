"""Client for Datadog Workflow Automation API (v2).

The datadog_api_client SDK has no Workflow Automation module, so this uses raw HTTP.
Same pattern as statuspages_client.py.
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from devops.datadog.base_client import DatadogBaseClient

logger = logging.getLogger(__name__)


class DatadogWorkflowsClient(DatadogBaseClient):
    """Raw HTTP client for Datadog Workflow Automation API v2."""

    def __init__(self):
        super().__init__()
        site = self._configuration.server_variables.get("site", "datadoghq.com")
        self._base_url = f"https://api.{site}/api/v2/workflows"
        self._session = requests.Session()
        self._session.headers.update(
            {
                "DD-API-KEY": self._configuration.api_key["apiKeyAuth"],
                "DD-APPLICATION-KEY": self._configuration.api_key["appKeyAuth"],
                "Content-Type": "application/json",
            }
        )

    def list_workflows(self) -> list[dict[str, Any]]:
        """List all workflows (summary only, spec is null). Returns the raw 'data' array."""
        response = self._session.get(self._base_url, params={"page[size]": 100})
        response.raise_for_status()
        return response.json().get("data", [])

    def list_workflows_full(self) -> list[dict[str, Any]]:
        """List all workflows with full details (including spec), fetched individually."""
        summaries = self.list_workflows()
        return [self.get_workflow(wf["id"]) for wf in summaries]

    def get_workflow(self, workflow_id: str) -> dict[str, Any]:
        """Get a single workflow by ID."""
        response = self._session.get(f"{self._base_url}/{workflow_id}")
        response.raise_for_status()
        return response.json().get("data", {})

    def create_workflow(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create a new workflow. payload is the full JSON:API body."""
        response = self._session.post(self._base_url, json=payload)
        response.raise_for_status()
        return response.json().get("data", {})

    def update_workflow(self, workflow_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Update an existing workflow. payload is the full JSON:API body."""
        response = self._session.patch(f"{self._base_url}/{workflow_id}", json=payload)
        response.raise_for_status()
        return response.json().get("data", {})
