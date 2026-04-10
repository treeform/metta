"""Shared Datadog Status Page mapping model and component ID constants.

Used by both synthetic tests and monitors to inject the
@workflow-monitor-status-page-automation handle into their message fields.

IDs discovered via: uv run python -m devops.datadog.cli statuspages list --page-id <id>
"""

from __future__ import annotations

from pydantic import BaseModel


class StatusPageMapping(BaseModel):
    """Maps a monitor or synthetic test to a Datadog Status Page component."""

    page_id: str
    component_id: str

    model_config = {"extra": "forbid"}

    def workflow_handle(self) -> str:
        return f'@workflow-monitor-status-page-automation(pageId="{self.page_id}",componentId="{self.component_id}")'


# Datadog Status Page IDs — stable UUIDs, update only if the page/components are recreated.
STATUS_PAGE_ID = "1ff907ff-ca53-402c-a6b4-6ad5c180f1d3"

# Website group
COMPONENT_WEBSITE = "de49318e-75d4-4e8b-84ff-14918931c992"

# Platform API group
COMPONENT_API = "8a794c8c-3336-41c3-8837-037d9017a7bc"
COMPONENT_SEASONS = "5c669e3b-c6b8-4368-b026-eda6177f422d"

# Replays group
COMPONENT_REPLAY_VIEWER = "f239795e-ad14-4168-bd2c-a054a6b26046"

# Tournament group
COMPONENT_MATCH_QUEUE = "5e24af85-0973-47f1-b232-d25c377db35c"
COMPONENT_MATCH_PROCESSING = "1533ddd5-38c5-4036-971e-664eadb6239a"
COMPONENT_SCORING = "5ea28009-94ab-4bef-805b-4054a61392cc"
COMPONENT_EPISODE_RECORDING = "c0afbfdd-279a-49bb-a8fd-95623f068772"
