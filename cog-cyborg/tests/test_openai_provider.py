from __future__ import annotations

import json
from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from cog_cyborg.memory import MemoryStore
from cog_cyborg.policy.openai_pilot import OpenAICyborgPolicy
from cog_cyborg.provider_utils import DEFAULT_OPENAI_MODEL, get_default_openai_model
from cog_cyborg.providers import coerce_code_review_response
from cog_cyborg.providers.models import CodeReviewRequest
from cog_cyborg.providers.openai import build_openai_client
from cog_cyborg.runtime.artifacts import DEBUG_ARTIFACT_DIR_ENV
from cog_cyborg.runtime.openai_pilot import OpenAIPilotSession, _OpenAICodeModeBackend
from cog_cyborg.test_support import build_state as _support_build_state
from mettagrid_sdk.sdk import SemanticEvent

from cogames.games.cogs_vs_clips.missions.machina_1 import make_cogsguard_mission
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


class _FakeChoice:
    def __init__(self, text: str, finish_reason: str = "stop") -> None:
        self.message = MagicMock(content=text)
        self.finish_reason = finish_reason


class _FakeUsage:
    def __init__(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens


class _FakeCompletionResponse:
    def __init__(self, text: str, prompt_tokens: int = 100, completion_tokens: int = 50) -> None:
        self.choices = [_FakeChoice(text)]
        self.usage = _FakeUsage(prompt_tokens, completion_tokens)


class _FakeChatCompletions:
    def __init__(self, texts: str | list[str]) -> None:
        self._texts = [texts] if isinstance(texts, str) else list(texts)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs) -> _FakeCompletionResponse:
        self.calls.append(kwargs)
        assert self._texts
        text = self._texts[0] if len(self._texts) == 1 else self._texts.pop(0)
        return _FakeCompletionResponse(text)


class _FakeOpenAIClient:
    def __init__(self, texts: str | list[str]) -> None:
        self.chat = MagicMock()
        self.chat.completions = _FakeChatCompletions(texts)


def _make_backend(texts: str | list[str]) -> tuple[_OpenAICodeModeBackend, _FakeOpenAIClient]:
    client = _FakeOpenAIClient(texts)
    backend = _OpenAICodeModeBackend(
        client=client,
        model="gpt-4.1",
        max_tokens=2200,
        temperature=0.0,
    )
    return backend, client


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
        lines.append(f'    sdk.log.register_review_trigger("{trigger_name}", "{trigger_prompt}", target="policy")')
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


def test_build_openai_client_returns_openai_instance() -> None:
    client = build_openai_client(api_key="sk-test-key")
    assert client.api_key == "sk-test-key"


def test_get_default_openai_model_returns_default(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    assert get_default_openai_model() == DEFAULT_OPENAI_MODEL


def test_get_default_openai_model_env_override(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
    assert get_default_openai_model() == "gpt-4o"


def test_openai_backend_extracts_text_from_choices() -> None:
    class _FakeMessage:
        content = '{"set_policy": "def step(sdk):\\n    return {}", "review_summary": "ok"}'

    class _FakeChoice:
        message = _FakeMessage()
        finish_reason = "stop"

    class _FakeUsage:
        prompt_tokens = 300
        completion_tokens = 150

    class _FakeResponse:
        choices = [_FakeChoice()]
        usage = _FakeUsage()

    class _FakeCompletions:
        def create(self, **kwargs):
            return _FakeResponse()

    class _FakeChat:
        completions = _FakeCompletions()

    class _FakeClient:
        chat = _FakeChat()

    backend = _OpenAICodeModeBackend(client=_FakeClient(), model="gpt-4.1", max_tokens=2200, temperature=0.0)
    request = CodeReviewRequest(agent_id=1, step=1, trigger_name="initial_generation", prompt="Generate.")
    response = backend(request)

    assert response.set_policy == "def step(sdk):\n    return {}"
    assert response.metadata["stop_reason"] == "stop"
    assert response.metadata["input_tokens"] == 300
    assert response.metadata["output_tokens"] == 150


def test_openai_backend_handles_none_usage() -> None:
    class _FakeMessage:
        content = '{"set_policy": "def step(sdk):\\n    return {}", "review_summary": "ok"}'

    class _FakeChoice:
        message = _FakeMessage()
        finish_reason = "length"

    class _FakeResponse:
        choices = [_FakeChoice()]
        usage = None

    class _FakeCompletions:
        def create(self, **kwargs):
            return _FakeResponse()

    class _FakeChat:
        completions = _FakeCompletions()

    class _FakeClient:
        chat = _FakeChat()

    backend = _OpenAICodeModeBackend(client=_FakeClient(), model="gpt-4.1", max_tokens=2200, temperature=0.0)
    request = CodeReviewRequest(agent_id=1, step=1, trigger_name="initial_generation", prompt="Generate.")
    response = backend(request)

    assert response.set_policy is not None
    assert response.metadata["stop_reason"] == "length"
    assert "input_tokens" not in response.metadata
    assert "output_tokens" not in response.metadata


def test_openai_backend_handles_empty_content() -> None:
    class _FakeMessage:
        content = None

    class _FakeChoice:
        message = _FakeMessage()
        finish_reason = "stop"

    class _FakeUsage:
        prompt_tokens = 100
        completion_tokens = 0

    class _FakeResponse:
        choices = [_FakeChoice()]
        usage = _FakeUsage()

    class _FakeCompletions:
        def create(self, **kwargs):
            return _FakeResponse()

    class _FakeChat:
        completions = _FakeCompletions()

    class _FakeClient:
        chat = _FakeChat()

    backend = _OpenAICodeModeBackend(client=_FakeClient(), model="gpt-4.1", max_tokens=2200, temperature=0.0)
    request = CodeReviewRequest(agent_id=1, step=1, trigger_name="initial_generation", prompt="Generate.")

    with pytest.raises(ValueError):
        backend(request)


def test_openai_backend_basic_call() -> None:
    response_json = json.dumps(
        {
            "set_policy": "def step(sdk):\n    return {'role': 'miner'}",
            "replace_scratchpad": "phase: resource_coverage",
            "review_summary": "Initial miner policy.",
        }
    )
    backend, client = _make_backend(response_json)

    request = CodeReviewRequest(
        agent_id=1,
        step=1,
        trigger_name="initial_generation",
        prompt="Generate the initial policy.",
    )
    response = backend(request)

    assert response.action == "memory_and_policy"
    assert response.set_policy == "def step(sdk):\n    return {'role': 'miner'}"
    assert response.replace_scratchpad == "phase: resource_coverage"
    assert response.metadata["stop_reason"] == "stop"
    assert response.metadata["input_tokens"] == 100
    assert response.metadata["output_tokens"] == 50
    assert "api_latency_ms" in response.metadata

    call = client.chat.completions.calls[0]
    assert call["model"] == "gpt-4.1"
    assert call["response_format"] == {"type": "json_object"}


def test_openai_backend_validation_retry() -> None:
    bad_response = "This is not JSON"
    good_response = json.dumps(
        {
            "set_policy": "def step(sdk):\n    return {'role': 'miner'}",
            "review_summary": "Fixed.",
        }
    )
    backend, client = _make_backend([bad_response, good_response])

    request = CodeReviewRequest(
        agent_id=1,
        step=1,
        trigger_name="initial_generation",
        prompt="Generate.",
    )
    response = backend(request)

    assert response.action == "policy"
    assert response.set_policy is not None
    assert response.metadata["validation_retry_count"] == 1
    assert len(client.chat.completions.calls) == 2


def test_openai_backend_memory_only_response() -> None:
    response_json = json.dumps(
        {
            "replace_scratchpad": "phase: economy_bootstrap",
            "replace_plan": "Focus on heart production.",
            "review_summary": "Memory update only.",
        }
    )
    backend, _ = _make_backend(response_json)

    request = CodeReviewRequest(
        agent_id=1,
        step=50,
        trigger_name="phase_shift",
        prompt="Update memory.",
    )
    response = backend(request)

    assert response.action == "memory"
    assert response.set_policy is None
    assert response.replace_scratchpad == "phase: economy_bootstrap"
    assert response.replace_plan == "Focus on heart production."


def test_coerce_response_with_openai_json_mode_output() -> None:
    raw = json.dumps(
        {
            "set_policy": "def step(sdk):\n    return {'role': 'aligner'}",
            "replace_scratchpad": "phase: aligner_pressure",
            "review_summary": "Switching to aligner.",
        }
    )
    response = coerce_code_review_response(raw)
    assert response.action == "memory_and_policy"
    assert response.set_policy == "def step(sdk):\n    return {'role': 'aligner'}"


def test_coerce_response_with_openai_extra_whitespace() -> None:
    raw = (
        "\n\n"
        + json.dumps(
            {
                "replace_scratchpad": "step: 42",
                "review_summary": "Updated step counter.",
            }
        )
        + "\n\n"
    )
    response = coerce_code_review_response(raw)
    assert response.action == "memory"
    assert response.replace_scratchpad == "step: 42"


def test_openai_pilot_session_uses_openai_backend() -> None:
    response_json = json.dumps(
        {
            "set_policy": "def step(sdk):\n    return {'role': 'miner'}",
            "review_summary": "Init.",
        }
    )
    client = _FakeOpenAIClient(response_json)
    session = OpenAIPilotSession(client=client, model="gpt-4.1", goal="Test goal")
    assert session.generation_count == 0
    assert session.current_objective == "resource_coverage"


def test_openai_pilot_session_resolves_api_key(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-key")
    session = OpenAIPilotSession(model="gpt-4.1")
    assert session.generation_count == 0


def test_openai_pilot_session_retries_non_json_review_response() -> None:
    client = _FakeOpenAIClient(
        [
            "Not JSON at all",
            _review_response(_directive_policy_source(note="retried")),
        ]
    )
    session = OpenAIPilotSession(client=client, model="gpt-4.1")
    memory = MemoryStore()

    directive = session.directive_for_state(_build_state(step=1), memory=memory)

    assert directive.note == "retried"
    assert session.generation_count == 1
    assert len(client.chat.completions.calls) == 2


def test_openai_cyborg_policy_parses_record_step_traces_false_string() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())

    policy = OpenAICyborgPolicy(
        env_info,
        model="gpt-4.1",
        client=_FakeOpenAIClient(""),
        record_step_traces="false",
    )

    assert cast(Any, policy)._pilot_session_kwargs["record_step_traces"] is False


def test_openai_cyborg_policy_uses_debug_artifact_dir_from_env(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(DEBUG_ARTIFACT_DIR_ENV, str(tmp_path))
    mission = make_cogsguard_mission(num_agents=1, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())

    policy = OpenAICyborgPolicy(
        env_info,
        model="gpt-4.1",
        client=_FakeOpenAIClient(_review_response(_directive_policy_source(note="opening coverage"))),
    )
    agent_policy = policy.agent_policy(0)

    assert cast(Any, agent_policy)._pilot_session.artifact_store is not None
