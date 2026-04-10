"""Pydantic models for Datadog synthetic test definitions."""

from __future__ import annotations

import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SyntheticAssertionType(str, Enum):
    STATUS_CODE = "statusCode"
    BODY = "body"
    JSON_PATH = "jsonPath"
    HEADER = "header"
    RESPONSE_TIME = "responseTime"


class SyntheticAssertion(BaseModel):
    type: SyntheticAssertionType
    operator: str  # "is", "contains", "lessThan", etc.
    target: str | int | float
    # For jsonPath assertions only:
    json_path: str | None = None
    target_json_path: str | None = None

    model_config = {"extra": "forbid"}


class SyntheticRequestMethod(str, Enum):
    GET = "GET"
    HEAD = "HEAD"
    POST = "POST"


class SyntheticRequest(BaseModel):
    method: SyntheticRequestMethod = SyntheticRequestMethod.GET
    url: str
    headers: dict[str, str] = Field(default_factory=dict)

    model_config = {"extra": "forbid"}


class SyntheticOptions(BaseModel):
    tick_every: int = 300  # seconds between runs (60 = 1min, 300 = 5min)
    min_failure_duration: int = 0  # seconds of failure before alerting
    min_location_failed: int = 2  # number of locations that must fail
    follow_redirects: bool = True
    retry_count: int = 1
    retry_interval: float = 500.0  # milliseconds between retries
    monitor_priority: int = 3

    model_config = {"extra": "forbid"}


class StatusPageMapping(BaseModel):
    """Maps a synthetic test to a Datadog Status Page component."""

    page_id: str
    component_id: str

    model_config = {"extra": "forbid"}

    def workflow_handle(self) -> str:
        return f'@workflow-monitor-status-page-automation(pageId="{self.page_id}",componentId="{self.component_id}")'


class SyntheticTest(BaseModel):
    name: str
    request: SyntheticRequest
    assertions: list[SyntheticAssertion]
    locations: list[str] = Field(default_factory=lambda: ["aws:us-east-1", "aws:eu-west-1"])
    tags: list[str] = Field(default_factory=list)
    message: str = ""
    options: SyntheticOptions = Field(default_factory=SyntheticOptions)
    status: str = "live"  # "live" or "paused"
    status_page: StatusPageMapping | None = None

    model_config = {"extra": "forbid"}

    def to_dict(self, env: str = "production") -> dict[str, Any]:
        """Convert to the dict format expected by synthetics_client.

        Injects standard tags (env, managed-by:code, service:sentinel, synthetic_key)
        so individual test definitions don't need to repeat them.
        """
        tags = [t for t in self.tags if not t.startswith("env:")]
        for tag in [f"env:{env}", "managed-by:code", "service:sentinel"]:
            if tag not in tags:
                tags.insert(0, tag)
        synthetic_key = synthetic_key_tag_for_name(self.name)
        if synthetic_key not in tags:
            tags.append(synthetic_key)

        message = self.message
        if self.status_page:
            handle = self.status_page.workflow_handle()
            if handle not in message:
                message = f"{message}\n\n{handle}".strip() if message else handle

        return {
            "name": self.name,
            "request": self.request.model_dump(),
            "assertions": [a.model_dump(exclude_none=True) for a in self.assertions],
            "locations": list(self.locations),
            "tags": tags,
            "message": message,
            "options": self.options.model_dump(),
            "status": self.status,
        }


def synthetic_key_tag_for_name(name: str) -> str:
    """Generate a stable synthetic_key tag from a test name."""
    normalized = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return f"synthetic_key:{normalized}"
