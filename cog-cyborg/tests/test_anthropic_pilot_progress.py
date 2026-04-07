from __future__ import annotations

import json

from cog_cyborg.memory import MemoryStore
from cog_cyborg.policy.anthropic_pilot import AnthropicPilotSession
from cog_cyborg.sdk_compat import GridPosition, MettagridState, SelfState, TeamSummary


class _FakeTextBlock:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeMessages:
    def __init__(self, text: str) -> None:
        self._text = text

    def create(self, **kwargs):
        del kwargs
        return type("FakeResponse", (), {"content": [_FakeTextBlock(self._text)]})()


class _FakeClient:
    def __init__(self, text: str) -> None:
        self.messages = _FakeMessages(text)


def _build_state(*, step: int) -> MettagridState:
    return MettagridState(
        game="cogsguard",
        step=step,
        self_state=SelfState(
            entity_id="agent-2",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 2, "team": "cogs"},
            inventory={},
        ),
        team_summary=TeamSummary(team_id="cogs", shared_inventory={}),
    )


def test_anthropic_pilot_build_sdk_includes_progress_snapshot() -> None:
    session = AnthropicPilotSession(
        client=_FakeClient(
            json.dumps({"set_policy": 'def step(sdk):\n    return {"role": "miner"}'})
        ),
        model="fake",
    )
    memory = MemoryStore()

    sdk = session._build_sdk(_build_state(step=4), memory=memory)

    assert sdk.progress is not None
    assert sdk.progress.objective == "resource_coverage"
    assert sdk.progress.metrics["objective_age_steps"] == 0
    assert sdk.progress.metrics["resource_types_missing"] == 4
    assert "coverage active" in sdk.progress.summary
