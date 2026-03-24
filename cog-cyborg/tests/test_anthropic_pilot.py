from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import cog_cyborg.runtime.anthropic_pilot as pilot_runtime_mod
import pytest
from cog_cyborg.memory import MemoryStore
from cog_cyborg.policy.anthropic_pilot import (
    AnthropicCyborgPolicy,
    AnthropicPilotSession,
)
from cog_cyborg.provider_utils import DEFAULT_ANTHROPIC_MODEL, DEFAULT_BEDROCK_MODEL
from cog_cyborg.test_support import build_artifact_store
from cog_cyborg.test_support import build_state as _support_build_state
from mettagrid_sdk.sdk import (
    SemanticEvent,
)

from cogames.games.cogs_vs_clips.missions.machina_1 import make_cogsguard_mission
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator.simulator import Simulation


class _FakeTextBlock:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeMessages:
    def __init__(self, texts: str | list[str]) -> None:
        self._texts = [texts] if isinstance(texts, str) else list(texts)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        assert self._texts
        text = self._texts[0] if len(self._texts) == 1 else self._texts.pop(0)
        return type("FakeResponse", (), {"content": [_FakeTextBlock(text)]})()


class _FakeClient:
    def __init__(self, texts: str | list[str]) -> None:
        self.messages = _FakeMessages(texts)


def _directive_policy_source(
    *,
    role: str = "miner",
    note: str = "opening coverage",
) -> str:
    lines = [
        "def step(sdk):",
        "    agent_id = sdk.helpers.agent_id()",
        "    objectives = sdk.helpers.shared_objectives()",
        "    current = next(",
        "        (item.split(':', 1)[1] for item in objectives if item.startswith('current_objective:')),",
        "        'resource_coverage',",
        "    )",
        "    resources = ['carbon', 'oxygen', 'germanium', 'silicon']",
    ]
    if role == "miner":
        lines.extend(
            [
                "    return {",
                "        'role': 'miner',",
                "        'resource_bias': resources[agent_id % len(resources)],",
                "        'objective': current,",
                f"        'note': {note!r},",
                "    }",
            ]
        )
    else:
        lines.append(f"    return {{'role': {role!r}, 'objective': current, 'note': {note!r}}}")
    return "\n".join(lines)


def _review_response(
    policy_source: str,
    *,
    scratchpad: str = "",
    plan: str = "",
    review_summary: str = "",
) -> str:
    payload = {
        "set_policy": policy_source,
        "review_summary": review_summary,
    }
    if scratchpad:
        payload["replace_scratchpad"] = scratchpad
    if plan:
        payload["replace_plan"] = plan
    return json.dumps(payload)


def _build_state(
    *,
    step: int,
    agent_id: int = 2,
    shared_inventory: dict[str, int] | None = None,
    inventory: dict[str, int] | None = None,
    recent_events: list[SemanticEvent] | None = None,
):
    return _support_build_state(
        step=step,
        agent_id=agent_id,
        shared_inventory=shared_inventory,
        inventory=inventory,
        recent_events=recent_events,
    )


def test_anthropic_backend_extracts_response_text_from_content_blocks() -> None:
    response = type(
        "FakeResponse",
        (),
        {
            "content": [_FakeTextBlock("first block"), _FakeTextBlock("second block")],
        },
    )()
    assert pilot_runtime_mod._response_text(response) == "first block"


def test_anthropic_backend_raises_on_empty_content() -> None:
    response = type("FakeResponse", (), {"content": []})()
    with pytest.raises(ValueError, match="did not include a text block"):
        pilot_runtime_mod._response_text(response)


@pytest.mark.parametrize(
    ("api_key", "expected_model"),
    [
        ("sk-direct-key", DEFAULT_ANTHROPIC_MODEL),
        (None, DEFAULT_BEDROCK_MODEL),
    ],
)
def test_anthropic_pilot_session_picks_default_model_for_resolved_provider(
    monkeypatch: pytest.MonkeyPatch,
    api_key: str | None,
    expected_model: str,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_USE_BEDROCK", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.setattr(pilot_runtime_mod, "build_anthropic_client", lambda *, api_key: _FakeClient(""))

    session = AnthropicPilotSession(api_key=api_key)

    assert cast(Any, session)._backend._model == expected_model


def test_anthropic_backend_extracts_metadata_from_api_response(tmp_path: Path) -> None:
    response_json = json.dumps(
        {
            "set_policy": "def step(sdk):\n    return {'role': 'miner'}",
            "review_summary": "Init.",
        }
    )

    class _FakeUsage:
        input_tokens = 500
        output_tokens = 200

    class _FakeResponseWithMetadata:
        content = [_FakeTextBlock(response_json)]
        stop_reason = "end_turn"
        usage = _FakeUsage()

    class _FakeMessagesWithMetadata:
        def create(self, **kwargs):
            return _FakeResponseWithMetadata()

    class _FakeClientWithMetadata:
        messages = _FakeMessagesWithMetadata()

    store = build_artifact_store(tmp_path)
    session = AnthropicPilotSession(client=_FakeClientWithMetadata(), model="fake", artifact_store=store)
    directive = session.directive_for_state(_build_state(step=1), memory=MemoryStore())
    decision = store.read_recent_decision_records(max_entries=1)[0]

    assert directive.role == "miner"
    assert session.generation_count == 1
    assert decision.metadata["stop_reason"] == "end_turn"
    assert decision.metadata["input_tokens"] == 500
    assert decision.metadata["output_tokens"] == 200


def test_anthropic_pilot_session_retries_non_json_review_response() -> None:
    fake_client = _FakeClient(
        [
            "I would keep mining germanium for now.",
            _review_response(_directive_policy_source(note="opening coverage")),
        ]
    )
    session = AnthropicPilotSession(client=fake_client, model="fake")

    directive = session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    assert directive.note == "opening coverage"
    assert len(fake_client.messages.calls) == 2


def test_anthropic_cyborg_policy_parses_record_step_traces_false_string() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())

    policy = AnthropicCyborgPolicy(
        env_info,
        model="fake",
        client=_FakeClient(""),
        record_step_traces="false",
    )

    assert cast(Any, policy)._pilot_session_kwargs["record_step_traces"] is False


def test_anthropic_cyborg_policy_keeps_runtime_timeout_in_sync_with_rollout_timeout() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())

    policy = AnthropicCyborgPolicy(
        env_info,
        model="fake",
        client=_FakeClient(""),
    )

    assert policy.action_timeout_ms == 30_000
    policy.agent_policy(0)
    session = cast(Any, policy)._pilot_sessions[0]
    assert session.timeout_seconds == 30.0

    policy.configure_action_timeout_ms(45_000)
    assert policy.action_timeout_ms == 45_000
    assert session.timeout_seconds == 45.0


def test_anthropic_cyborg_policy_uses_per_agent_pilots_to_steer_semantic_baseline() -> None:
    fake_client = _FakeClient(_review_response(_directive_policy_source(note="opening coverage")))

    mission = make_cogsguard_mission(num_agents=8, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())
    sim = Simulation(mission.make_env())
    policy = AnthropicCyborgPolicy(env_info, model="fake", client=fake_client, background_reviews=False)

    agent_zero = policy.agent_policy(0)
    action_zero = agent_zero.step(sim.agent(0).observation)
    infos_zero = agent_zero.infos
    agent_one = policy.agent_policy(1)
    action_one = agent_one.step(sim.agent(1).observation)
    infos_one = agent_one.infos

    assert action_zero.name in env_info.action_names
    assert action_one.name in env_info.action_names
    assert agent_zero._current_directive.role == "miner"
    assert agent_zero._current_directive.resource_bias == "carbon"
    assert agent_zero._current_directive.objective == "resource_coverage"
    assert infos_zero["subtask"]
    assert infos_zero["phase"]
    visible_infos_zero = {key: value for key, value in infos_zero.items() if not key.startswith("__")}
    assert set(visible_infos_zero) <= {"subtask", "phase", "target_kind", "target_position"}
    assert "__sidecar_debug__" not in infos_zero
    assert "## Step" in infos_zero["__monologue_transcript_tail"]
    assert agent_one._current_directive.role == "miner"
    assert agent_one._current_directive.resource_bias == "oxygen"
    assert agent_one._current_directive.objective == "resource_coverage"
    assert infos_one["subtask"]
    assert infos_one["phase"]
    visible_infos_one = {key: value for key, value in infos_one.items() if not key.startswith("__")}
    assert set(visible_infos_one) <= {"subtask", "phase", "target_kind", "target_position"}
    assert "__sidecar_debug__" not in infos_one
    assert "## Step" in infos_one["__monologue_transcript_tail"]
    assert len(fake_client.messages.calls) == 2


def test_anthropic_cyborg_policy_collects_resources_in_live_simulation() -> None:
    fake_client = _FakeClient(_review_response(_directive_policy_source(note="opening coverage")))

    mission = make_cogsguard_mission(num_agents=8, max_steps=120)
    env_cfg = mission.make_env()
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    sim = Simulation(env_cfg, seed=42)
    policy = AnthropicCyborgPolicy(env_info, model="fake", client=fake_client)

    for _step in range(120):
        for agent_id in range(sim.num_agents):
            action = policy.agent_policy(agent_id).step(sim.agent(agent_id).observation)
            sim.agent(agent_id).set_action(action)
        sim.step()

    gained_by_resource = {
        resource: sum(agent_stats.get(f"{resource}.gained", 0.0) for agent_stats in sim.episode_stats["agent"])
        for resource in ("carbon", "oxygen", "germanium", "silicon")
    }

    assert any(amount > 0 for amount in gained_by_resource.values())
    assert sum(gained_by_resource.values()) > 0
    assert len(fake_client.messages.calls) >= sim.num_agents
