from __future__ import annotations

import json
from typing import Any, cast

import pytest
from cog_cyborg.memory import MemoryStore
from cog_cyborg.policy.anthropic_pilot import (
    AnthropicCyborgPolicy,
    AnthropicPilotSession,
)
from cog_cyborg.runtime.anthropic_pilot import _response_text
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


def _prompt_text(fake_client: _FakeClient, call_index: int) -> str:
    call = cast(dict[str, Any], fake_client.messages.calls[call_index])
    messages = cast(list[dict[str, Any]], call["messages"])
    return cast(str, messages[0]["content"])


def _directive_policy_source(
    *,
    role: str = "miner",
    note: str = "opening coverage",
    register_trigger: bool = False,
    trigger_name: str = "enemy_seen",
    trigger_prompt: str = "Replan after contact.",
    review_step: int | None = None,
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
    if register_trigger or review_step is not None:
        lines.extend(
            [
                f'    sdk.log.register_review_trigger("{trigger_name}", "{trigger_prompt}", target="policy")',
            ]
        )
    if review_step is not None:
        lines.extend(
            [
                f"    if sdk.state.step == {review_step}:",
                "        sdk.log.write(",
                "            LogRecord(",
                '                level="warning",',
                '                message="Switch roles.",',
                "                step=sdk.state.step,",
                (
                    f'                review=ReviewRequest(trigger_name="{trigger_name}", '
                    'prompt="Switch roles.", target="policy"),'
                ),
                "            )",
                "        )",
            ]
        )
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
    assert _response_text(response) == "first block"


def test_anthropic_backend_raises_on_empty_content() -> None:
    response = type("FakeResponse", (), {"content": []})()
    with pytest.raises(ValueError, match="did not include a text block"):
        _response_text(response)


def test_anthropic_backend_extracts_metadata_from_api_response() -> None:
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

    session = AnthropicPilotSession(client=_FakeClientWithMetadata(), model="fake")
    directive = session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    assert directive.role == "miner"
    assert session.generation_count == 1
    snapshot = session.debug_snapshot()
    review_event = snapshot["events"][0]
    assert review_event["stop_reason"] == "end_turn"
    assert review_event["input_tokens"] == 500
    assert review_event["output_tokens"] == 200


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
    retry_prompt = _prompt_text(fake_client, 1)
    assert "Previous output failed validation" in retry_prompt
    assert "Return only the compact JSON object" in retry_prompt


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


def test_anthropic_cyborg_policy_uses_per_agent_pilots_to_steer_semantic_baseline() -> None:
    fake_client = _FakeClient(_review_response(_directive_policy_source(note="opening coverage")))

    mission = make_cogsguard_mission(num_agents=8, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())
    sim = Simulation(mission.make_env())
    policy = AnthropicCyborgPolicy(env_info, model="fake", client=fake_client)

    action_zero = policy.agent_policy(0).step(sim.agent(0).observation)
    infos_zero = policy.agent_policy(0).infos
    action_one = policy.agent_policy(1).step(sim.agent(1).observation)
    infos_one = policy.agent_policy(1).infos

    assert action_zero.name in env_info.action_names
    assert action_one.name in env_info.action_names
    assert infos_zero["directive_role"] == "miner"
    assert infos_zero["directive_resource_bias"] == "carbon"
    assert infos_zero["directive_objective"] == "resource_coverage"
    assert infos_zero["pilot_generation_count"] == 1
    assert infos_zero["__sidecar_debug__"]["events"][0]["kind"] == "llm_review"
    assert infos_zero["__sidecar_debug__"]["events"][0]["raw_response_text"]
    assert infos_one["directive_role"] == "miner"
    assert infos_one["directive_resource_bias"] == "oxygen"
    assert infos_one["pilot_generation_count"] == 1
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
