from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import cog_cyborg.runtime.anthropic_pilot as pilot_runtime_mod
import pytest
from cogas_agents.policy.scripted_agent.slanky.context import (
    SlankyContext,
    StateSnapshot,
)
from cogas_agents.policy.scripted_agent.slanky.entity_map import Entity, EntityMap
from cogas_agents.policy.scripted_agent.slanky.goals.aligner import AlignJunctionGoal
from cogas_agents.policy.scripted_agent.slanky.navigator import Navigator
from cogas_agents.policy.scripted_agent.slanky.policy import (
    SlankyBrain,
    SlankyAgentPolicy,
    SlankyPolicy,
    build_slanky_config,
)
from cog_cyborg.memory import MemoryStore
from cog_cyborg.policy.anthropic_pilot import (
    AnthropicCogletPolicy,
    AnthropicCyborgPolicy,
    AnthropicPilotSession,
)
from cog_cyborg.provider_utils import DEFAULT_ANTHROPIC_MODEL, DEFAULT_BEDROCK_MODEL
from cog_cyborg.sdk_compat import MacroDirective, SemanticEvent
from cog_cyborg.runtime.pilot_runtime_common import SharedPilotContext
from cog_cyborg.test_support import build_artifact_store
from cog_cyborg.test_support import build_state as _support_build_state

from cogames.games.cogs_vs_clips.missions.machina_1 import make_cogsguard_mission
from mettagrid.config.mettagrid_config import TalkConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import AgentObservation, Location, VisibleTalk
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


class _DirectivePilotSession:
    def __init__(self, directive_factory) -> None:
        self.artifact_store = None
        self.generation_count = 1
        self.current_objective = "resource_coverage"
        self.last_generation_reason = "initial_generation"
        self.last_generation_step: int | None = None
        self.using_local_starter_policy = False
        self._directive_factory = directive_factory

    def directive_for_state(self, state, memory) -> MacroDirective:
        directive = self._directive_factory(state, memory)
        self.current_objective = directive.objective or "resource_coverage"
        return directive

    def debug_snapshot(self) -> dict[str, object]:
        return {"events": []}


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
        lines.append(
            f"    return {{'role': {role!r}, 'objective': current, 'note': {note!r}}}"
        )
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
    visible_talk: list[VisibleTalk] | None = None,
    recent_events: list[SemanticEvent] | None = None,
):
    return _support_build_state(
        step=step,
        agent_id=agent_id,
        shared_inventory=shared_inventory,
        inventory=inventory,
        visible_talk=visible_talk,
        recent_events=recent_events,
    )


def _copy_observation_with_talk(
    observation: AgentObservation, *, talk: list[VisibleTalk]
) -> AgentObservation:
    return AgentObservation(
        agent_id=observation.agent_id,
        tokens=list(observation.tokens),
        talk=talk,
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
    monkeypatch.setattr(
        pilot_runtime_mod, "build_anthropic_client", lambda *, api_key: _FakeClient("")
    )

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
    session = AnthropicPilotSession(
        client=_FakeClientWithMetadata(), model="fake", artifact_store=store
    )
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


def test_anthropic_pilot_session_preserves_explicit_talk_directive_field() -> None:
    session = AnthropicPilotSession(
        client=_FakeClient(
            _review_response(
                "\n".join(
                    [
                        "def step(sdk):",
                        "    return {",
                        "        'role': 'miner',",
                        "        'objective': 'resource_coverage',",
                        "        'talk': 'Scout east lane.',",
                        "        'note': 'opening coverage',",
                        "    }",
                    ]
                )
            )
        ),
        model="fake",
    )

    directive = session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    assert directive.role == "miner"
    assert directive.talk == "Scout east lane."


def test_anthropic_pilot_prompt_includes_visible_talk_and_preserves_talk_reply() -> (
    None
):
    fake_client = _FakeClient(
        _review_response(
            "\n".join(
                [
                    "def step(sdk):",
                    "    return {",
                    "        'role': 'miner',",
                    "        'objective': 'resource_coverage',",
                    "        'talk': 'Apples heard, bananas confirmed.',",
                    "    }",
                ]
            )
        )
    )
    session = AnthropicPilotSession(
        client=fake_client,
        model="fake",
        shared_context=SharedPilotContext(
            talk_enabled=True, talk_max_length=140, talk_cooldown_steps=50
        ),
    )

    directive = session.directive_for_state(
        _build_state(
            step=51,
            visible_talk=[
                VisibleTalk(
                    agent_id=1,
                    location=Location(row=0, col=1),
                    text="Apples on west lane.",
                    remaining_steps=12,
                ),
                VisibleTalk(
                    agent_id=2,
                    location=Location(row=0, col=2),
                    text="Bananas on east lane.",
                    remaining_steps=11,
                ),
            ],
        ),
        memory=MemoryStore(),
    )
    assert directive.talk == "Apples heard, bananas confirmed."


def test_anthropic_agent_policy_does_not_autofill_startup_talk_when_llm_omits_it() -> (
    None
):
    mission = make_cogsguard_mission(num_agents=1, max_steps=20)
    env_cfg = mission.make_env()
    env_cfg.game.talk = TalkConfig(enabled=True, max_length=140, cooldown_steps=50)
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    agent_policy = cast(
        AnthropicCogletPolicy,
        AnthropicCyborgPolicy(
            env_info, model="fake", client=_FakeClient("")
        ).agent_policy(0),
    )
    cast(Any, agent_policy)._pilot_session = _DirectivePilotSession(
        lambda state, memory: MacroDirective(
            role="miner", objective="resource_coverage", resource_bias="oxygen"
        )
    )
    sim = Simulation(env_cfg, seed=42)

    action = agent_policy.step(sim.agent(0).observation)

    assert action.talk is None


def test_anthropic_agent_policy_does_not_autofill_reply_talk_for_visible_teammate_message() -> (
    None
):
    mission = make_cogsguard_mission(num_agents=2, max_steps=80)
    env_cfg = mission.make_env()
    env_cfg.game.talk = TalkConfig(enabled=True, max_length=140, cooldown_steps=50)
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    agent_policy = cast(
        AnthropicCogletPolicy,
        AnthropicCyborgPolicy(
            env_info, model="fake", client=_FakeClient("")
        ).agent_policy(0),
    )
    cast(Any, agent_policy)._pilot_session = _DirectivePilotSession(
        lambda state, memory: MacroDirective(
            role="aligner", objective="aligner_pressure", target_region="west_lane"
        )
    )
    sim = Simulation(env_cfg, seed=42)
    center_row = env_info.obs_height // 2
    center_col = env_info.obs_width // 2

    action = agent_policy.step(
        _copy_observation_with_talk(
            sim.agent(0).observation,
            talk=[
                VisibleTalk(
                    agent_id=1,
                    location=Location(row=center_row, col=center_col + 1),
                    text="Holding west junction.",
                    remaining_steps=25,
                )
            ],
        )
    )

    assert action.talk is None


def test_anthropic_agent_policies_can_exchange_visible_talk() -> None:
    mission = make_cogsguard_mission(num_agents=2, max_steps=80)
    env_cfg = mission.make_env()
    env_cfg.game.talk = TalkConfig(enabled=True, max_length=140, cooldown_steps=50)
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    policy = AnthropicCyborgPolicy(env_info, model="fake", client=_FakeClient(""))
    agent_zero = cast(AnthropicCogletPolicy, policy.agent_policy(0))
    agent_one = cast(AnthropicCogletPolicy, policy.agent_policy(1))
    cast(Any, agent_zero)._pilot_session = _DirectivePilotSession(
        lambda state, memory: MacroDirective(
            role="aligner",
            objective="aligner_pressure",
            target_region="west_lane",
            talk="Holding west junction.",
        )
    )
    cast(Any, agent_one)._pilot_session = _DirectivePilotSession(
        lambda state, memory: MacroDirective(
            role="aligner",
            objective="aligner_pressure",
            target_region="east_lane",
            talk=(
                "Copy. Holding east junction."
                if any(
                    entity.attributes.get("talk_text") == "Holding west junction."
                    for entity in state.visible_entities
                )
                else None
            ),
        )
    )
    sim = Simulation(env_cfg, seed=42)
    center_row = env_info.obs_height // 2
    center_col = env_info.obs_width // 2

    action_zero = agent_zero.step(sim.agent(0).observation)
    action_one = agent_one.step(
        _copy_observation_with_talk(
            sim.agent(1).observation,
            talk=[
                VisibleTalk(
                    agent_id=0,
                    location=Location(row=center_row, col=center_col + 1),
                    text=action_zero.talk or "",
                    remaining_steps=12,
                )
            ],
        )
    )

    assert action_zero.talk == "Holding west junction."
    assert action_one.talk == "Copy. Holding east junction."


def test_anthropic_cyborg_policy_parses_starter_review_step_string() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())

    policy = AnthropicCyborgPolicy(
        env_info,
        model="fake",
        client=_FakeClient(""),
        starter_review_step="240",
    )

    assert cast(Any, policy)._starter_review_step == 240


def test_anthropic_cyborg_policy_keeps_runtime_timeout_in_sync_with_rollout_timeout() -> (
    None
):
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


def test_anthropic_cyborg_policy_starts_from_slanky_without_initial_llm_generation() -> (
    None
):
    fake_client = _FakeClient("")

    mission = make_cogsguard_mission(num_agents=8, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())
    sim = Simulation(mission.make_env())
    policy = AnthropicCyborgPolicy(
        env_info, model="fake", client=fake_client, background_reviews=False
    )
    slanky = SlankyPolicy(env_info)

    agent_zero = policy.agent_policy(0)
    action_zero = agent_zero.step(sim.agent(0).observation)
    expected_zero = slanky.agent_policy(0).step(sim.agent(0).observation)
    infos_zero = agent_zero.infos
    agent_one = policy.agent_policy(1)
    action_one = agent_one.step(sim.agent(1).observation)
    expected_one = slanky.agent_policy(1).step(sim.agent(1).observation)
    infos_one = agent_one.infos

    assert action_zero.name == expected_zero.name
    assert action_one.name == expected_one.name
    assert isinstance(cast(Any, agent_zero)._slanky_agent_policy, SlankyAgentPolicy)
    assert agent_zero._current_directive.objective == "resource_coverage"
    assert agent_zero._current_directive.note == "starter_slanky"
    assert infos_zero["pilot_low_level_policy"] == "slanky"
    assert infos_zero["goal"]
    assert "__sidecar_debug__" not in infos_zero
    assert "## Step" in infos_zero["__monologue_transcript_tail"]
    assert agent_one._current_directive.objective == "resource_coverage"
    assert agent_one._current_directive.note == "starter_slanky"
    assert infos_one["pilot_low_level_policy"] == "slanky"
    assert infos_one["goal"]
    assert "__sidecar_debug__" not in infos_one
    assert "## Step" in infos_one["__monologue_transcript_tail"]
    assert len(fake_client.messages.calls) == 0


def test_slanky_agent_policy_reuses_shared_state_object() -> None:
    mission = make_cogsguard_mission(num_agents=2, max_steps=20)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())
    config = build_slanky_config(env_info)
    shared: dict[str, object] = {}

    agent_zero = SlankyAgentPolicy(env_info, agent_id=0, config=config, shared=shared)
    agent_one = SlankyAgentPolicy(env_info, agent_id=1, config=config, shared=shared)

    assert cast(Any, agent_zero)._shared is shared
    assert cast(Any, agent_one)._shared is shared
    assert cast(Any, agent_zero)._base_policy._shared is shared
    assert cast(Any, agent_one)._base_policy._shared is shared


def test_anthropic_cyborg_policy_collects_resources_in_live_simulation() -> None:
    fake_client = _FakeClient("")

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
        resource: sum(
            agent_stats.get(f"{resource}.gained", 0.0)
            for agent_stats in sim.episode_stats["agent"]
        )
        for resource in ("carbon", "oxygen", "germanium", "silicon")
    }

    assert any(amount > 0 for amount in gained_by_resource.values())
    assert sum(gained_by_resource.values()) > 0


def test_anthropic_cyborg_policy_processes_starter_review_checkpoint() -> None:
    fake_client = _FakeClient(
        _review_response(_directive_policy_source(note="checkpoint rewrite"))
    )

    mission = make_cogsguard_mission(num_agents=1, max_steps=180)
    env_cfg = mission.make_env()
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    sim = Simulation(env_cfg, seed=42)
    policy = AnthropicCyborgPolicy(
        env_info,
        model="fake",
        client=fake_client,
        background_reviews=False,
        starter_review_step=160,
    )

    for _step in range(159):
        action = policy.agent_policy(0).step(sim.agent(0).observation)
        sim.agent(0).set_action(action)
        sim.step()

    assert len(fake_client.messages.calls) == 0

    for _step in range(2):
        action = policy.agent_policy(0).step(sim.agent(0).observation)
        sim.agent(0).set_action(action)
        sim.step()

    session = cast(Any, policy)._pilot_sessions[0]
    agent_policy = cast(Any, policy.agent_policy(0))

    assert len(fake_client.messages.calls) == 1
    assert session.generation_count == 2
    assert session.last_generation_reason == "starter_review_checkpoint"
    assert agent_policy._current_directive.note == "checkpoint rewrite"


def test_slanky_single_agent_miner_resolves_team_alignment_and_gets_gear() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=25)
    env_cfg = mission.make_env()
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    sim = Simulation(env_cfg, seed=42)
    policy = SlankyAgentPolicy(
        env_info,
        agent_id=0,
        config=build_slanky_config(env_info),
        shared={},
    )

    for _step in range(25):
        action = policy.step(sim.agent(0).observation)
        sim.agent(0).set_action(action)
        sim.step()

    agent_state = policy.agent_state
    assert agent_state is not None
    assert agent_state.my_team_alignment == "cogs"
    assert sim.episode_stats["agent"][0].get("miner.gained", 0.0) >= 1.0


def test_aligner_does_not_retarget_just_aligned_junction_on_stale_map() -> None:
    entity_map = EntityMap()
    entity_map.entities[(0, 0)] = Entity(
        type="hub", properties={"alignment": "cogs"}, last_seen=10
    )
    entity_map._type_index["hub"] = {(0, 0)}
    entity_map.entities[(1, 0)] = Entity(
        type="junction", properties={"alignment": None}, last_seen=10
    )
    entity_map.entities[(3, 0)] = Entity(
        type="junction", properties={"alignment": None}, last_seen=10
    )
    entity_map._type_index["junction"] = {(1, 0), (3, 0)}

    goal = AlignJunctionGoal()
    ctx = SlankyContext(
        state=StateSnapshot(position=(0, 0), heart=1, aligner_gear=True),
        role="aligner",
        map=entity_map,
        blackboard={
            "_align_nav_target": (1, 0),
            "_align_prev_heart": 2,
        },
        navigator=Navigator(),
        trace=None,
        action_names=[],
        agent_id=0,
        step=10,
        team_alignment="cogs",
        shared={"_claimed_junctions": {}, "_shared_junctions": {}},
    )

    goal._track_contested_junctions(ctx)

    assert ctx.blackboard["_aligned_junctions"] == {(1, 0): 10}
    assert goal._find_best_target(ctx) == (3, 0)


def test_aligner_does_not_retarget_previously_aligned_junction_without_fresh_contradiction() -> (
    None
):
    entity_map = EntityMap()
    entity_map.entities[(0, 0)] = Entity(
        type="hub", properties={"alignment": "cogs"}, last_seen=80
    )
    entity_map._type_index["hub"] = {(0, 0)}
    entity_map.entities[(1, 0)] = Entity(
        type="junction", properties={"alignment": None}, last_seen=40
    )
    entity_map.entities[(3, 0)] = Entity(
        type="junction", properties={"alignment": None}, last_seen=80
    )
    entity_map._type_index["junction"] = {(1, 0), (3, 0)}

    goal = AlignJunctionGoal()
    ctx = SlankyContext(
        state=StateSnapshot(position=(0, 0), heart=1, aligner_gear=True),
        role="aligner",
        map=entity_map,
        blackboard={"_aligned_junctions": {(1, 0): 40}},
        navigator=Navigator(),
        trace=None,
        action_names=[],
        agent_id=0,
        step=80,
        team_alignment="cogs",
        shared={"_claimed_junctions": {}, "_shared_junctions": {}},
    )

    assert goal._find_best_target(ctx) == (3, 0)


def test_aligner_drops_alignment_memory_after_fresh_neutral_observation() -> None:
    entity_map = EntityMap()
    entity_map.entities[(0, 0)] = Entity(
        type="hub", properties={"alignment": "cogs"}, last_seen=12
    )
    entity_map._type_index["hub"] = {(0, 0)}
    entity_map.entities[(1, 0)] = Entity(
        type="junction", properties={"alignment": None}, last_seen=12
    )
    entity_map._type_index["junction"] = {(1, 0)}

    goal = AlignJunctionGoal()
    ctx = SlankyContext(
        state=StateSnapshot(position=(0, 0), heart=1, aligner_gear=True),
        role="aligner",
        map=entity_map,
        blackboard={"_aligned_junctions": {(1, 0): 10}, "_align_prev_heart": 1},
        navigator=Navigator(),
        trace=None,
        action_names=[],
        agent_id=0,
        step=12,
        team_alignment="cogs",
        shared={"_claimed_junctions": {}, "_shared_junctions": {}},
    )

    goal._track_contested_junctions(ctx)

    assert ctx.blackboard["_aligned_junctions"] == {}
    assert ctx.blackboard["_contested_junctions"] == {(1, 0): 1}


def test_slanky_role_change_clears_stale_aligner_claims_and_nav_state() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=25)
    env_cfg = mission.make_env()
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    sim = Simulation(env_cfg, seed=42)
    shared: dict[str, object] = {"_claimed_junctions": {(2, 3): (0, 10)}}
    policy = SlankyAgentPolicy(
        env_info,
        agent_id=0,
        config=build_slanky_config(env_info),
        shared=shared,
    )
    policy.reset(simulation=sim)

    agent_state = policy.agent_state
    assert agent_state is not None
    agent_state.role = "aligner"
    agent_state.blackboard["_align_nav_target"] = (2, 3)
    agent_state.blackboard["_align_nav_steps"] = 4

    policy.apply_strategy(role="miner", resource_bias=None, step_index=11)
    _ = policy.step(sim.agent(0).observation)

    agent_state = policy.agent_state
    assert agent_state is not None
    assert agent_state.role == "miner"
    assert "_align_nav_target" not in agent_state.blackboard
    assert "_align_nav_steps" not in agent_state.blackboard
    assert shared["_claimed_junctions"] == {}


def test_slanky_idle_reset_still_clears_cached_targets_without_tracing() -> None:
    mission = make_cogsguard_mission(num_agents=1, max_steps=60)
    env_cfg = mission.make_env()
    env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    brain = SlankyBrain(
        env_info,
        agent_id=0,
        role="miner",
        trace_enabled=False,
        shared={},
    )
    agent_state = brain.initial_agent_state()
    agent_state.step = 40
    agent_state.blackboard["_last_useful_step"] = 0
    agent_state.blackboard["target_resource"] = "silicon"
    agent_state.navigator._cached_path = [(0, 0), (0, 1)]
    agent_state.navigator._cached_target = (0, 1)

    brain._apply_idle_reset(agent_state, trace=None)

    assert agent_state.navigator._cached_path is None
    assert agent_state.navigator._cached_target is None
    assert "target_resource" not in agent_state.blackboard
