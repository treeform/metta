from unittest.mock import MagicMock

from metta.games.diplomacy.agent.diplomacy_agent.policy import (
    _AGENT_STYLES,
    AnthropicDiplomacyPolicy,
    DiplomacyAgentState,
    DiplomacyBrain,
    DiplomacyEntity,
    DiplomacyObservation,
    DiplomacyPolicy,
    DiplomacySummitAnthropicController,
    DiplomacySummitOpenAIController,
    DiplomacyVisibleTalk,
    LLMDiplomacyBrain,
    OpenAIDiplomacyPolicy,
)
from metta.games.games import make_game
from mettagrid.policy.loader import discover_and_register_policies, resolve_policy_class_path
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import AgentObservation


class _FakeChoice:
    def __init__(self, text: str) -> None:
        self.message = MagicMock(content=text)


class _FakeCompletionResponse:
    def __init__(self, text: str) -> None:
        self.choices = [_FakeChoice(text)]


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


class _FakeTextBlock:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeMessages:
    def __init__(self, texts: str | list[str]) -> None:
        self._texts = [texts] if isinstance(texts, str) else list(texts)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs) -> object:
        self.calls.append(kwargs)
        assert self._texts
        text = self._texts[0] if len(self._texts) == 1 else self._texts.pop(0)
        return type("FakeResponse", (), {"content": [_FakeTextBlock(text)]})()


class _FakeAnthropicClient:
    def __init__(self, texts: str | list[str]) -> None:
        self.messages = _FakeMessages(texts)


def test_diplomacy_policy_is_discoverable_by_short_name() -> None:
    discover_and_register_policies("metta.games.diplomacy.agent.diplomacy_agent")
    class_path = resolve_policy_class_path("diplomacy_agent")
    assert class_path.endswith("DiplomacyPolicy")


def test_openai_diplomacy_policy_is_discoverable_by_short_name() -> None:
    discover_and_register_policies("metta.games.diplomacy.agent.diplomacy_agent")
    class_path = resolve_policy_class_path("openai-diplomacy")
    assert class_path.endswith("OpenAIDiplomacyPolicy")


def test_anthropic_diplomacy_policy_is_discoverable_by_short_name() -> None:
    discover_and_register_policies("metta.games.diplomacy.agent.diplomacy_agent")
    class_path = resolve_policy_class_path("anthropic-diplomacy")
    assert class_path.endswith("AnthropicDiplomacyPolicy")


def test_diplomacy_policy_returns_valid_actions() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)

    policy = DiplomacyPolicy(env_info)
    action = policy.agent_policy(0).step(AgentObservation(agent_id=0, tokens=[]))

    assert action.name in env_info.action_names


def test_diplomacy_policy_agent_styles_are_unique() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)

    assert len(_AGENT_STYLES) == len(set(_AGENT_STYLES))

    first_cycle_styles = [
        DiplomacyBrain(env_info, agent_id).initial_agent_state().style for agent_id in range(len(_AGENT_STYLES))
    ]
    assert len(set(first_cycle_styles)) == len(_AGENT_STYLES)


def test_diplomacy_policy_idle_raiders_prioritize_supply_centers_during_fall_orders() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="raider")
    state.known_entities[(102, 100)] = DiplomacyEntity(
        type="supply_center",
        position=(102, 100),
        inventory={"country_b": 1},
        last_seen_step=0,
    )

    target = brain._choose_target_type(
        DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1},
            global_obs={"season_fall": 1, "phase_orders": 1},
            visible_entities={},
        ),
        state,
    )

    assert target == "supply_center"


def test_diplomacy_policy_prioritizes_incident_response_for_non_raiders_with_influence() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="trader")

    target = brain._choose_target_type(
        DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1, "influence": 1},
            global_obs={"incident_pending": 2},
            visible_entities={},
        ),
        state,
    )

    assert target == "country_a_hub"


def test_diplomacy_policy_infos_include_overlay_and_targeting() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.known_entities[(102, 100)] = DiplomacyEntity(
        type="supply_center",
        position=(102, 100),
        inventory={"country_b": 1},
        last_seen_step=0,
    )
    obs = DiplomacyObservation(
        position=(100, 100),
        inventory={"country_a": 1},
        global_obs={
            "campaign_year": 1901,
            "season_fall": 1,
            "phase_orders": 1,
            "win_score": 12,
            "defeat_pressure": 4,
            "country_a.centers": 1,
            "country_b.centers": 2,
            "country_c.centers": 0,
        },
        visible_entities={},
    )
    brain._parse_observation = lambda _raw, _state: obs  # type: ignore[method-assign]

    action, _ = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)

    assert action.name in env_info.action_names
    assert brain._infos["objective"] == "supply center"
    assert brain._infos["phase"] == "Fall Orders"
    assert brain._infos["leader"] == "B (2 centers)"
    assert brain._infos["target"] == [2, 0]
    assert len(brain._infos["tutorial_overlay_phases"]) == 4


def test_diplomacy_policy_defaults_zero_phase_flags_to_orders() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)

    assert brain._phase_label({}) == "Spring Orders"


def test_diplomacy_policy_infers_country_station_from_visible_home_hub_when_unassigned() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.known_entities[(100, 96)] = DiplomacyEntity(
        type="country_a_hub",
        position=(100, 96),
        inventory={},
        last_seen_step=0,
    )

    action_name, target_type, target_pos = brain._select_action(
        DiplomacyObservation(
            position=(100, 100),
            inventory={},
            global_obs={},
            visible_entities={},
        ),
        state,
    )

    assert action_name in env_info.action_names
    assert target_type == "country_a_station"
    assert target_pos == (108, 104)


def test_diplomacy_policy_infers_reactor_from_visible_home_station() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.known_entities[(100, 96)] = DiplomacyEntity(
        type="country_a_station",
        position=(100, 96),
        inventory={},
        last_seen_step=0,
    )

    action_name, target_type, target_pos = brain._select_action(
        DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1},
            global_obs={},
            visible_entities={},
        ),
        state,
    )

    assert action_name in env_info.action_names
    assert target_type == "reactor_station"
    assert target_pos == (107, 108)


def test_diplomacy_policy_infers_home_hub_from_visible_home_station() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40)
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="trader")
    state.known_entities[(100, 96)] = DiplomacyEntity(
        type="country_a_station",
        position=(100, 96),
        inventory={},
        last_seen_step=0,
    )

    action_name, target_type, target_pos = brain._select_action(
        DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1, "influence": 1},
            global_obs={},
            visible_entities={},
        ),
        state,
    )

    assert action_name in env_info.action_names
    assert target_type == "country_a_hub"
    assert target_pos == (92, 88)


def test_diplomacy_policy_emits_talk_during_discussion_phase() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.known_entities[(100, 100)] = DiplomacyEntity(
        type="reactor_station",
        position=(100, 100),
        inventory={},
        last_seen_step=0,
    )
    obs = DiplomacyObservation(
        position=(100, 100),
        inventory={"country_a": 1, "intel": 1},
        global_obs={"campaign_year": 1901, "season_spring": 1, "phase_discussion": 1},
        visible_entities={},
    )
    brain._parse_observation = lambda _raw, _state: obs  # type: ignore[method-assign]

    action, state = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)

    assert action.name in env_info.action_names
    assert action.talk == "A: summit first. I will carry terms to B."
    assert state.last_sent_talk_step == 1
    assert brain._infos["phase"] == "Spring Discussion"
    assert brain._infos["discussion_phase"] == 1
    assert brain._infos["discussion_target"] == "country b hub"


def test_diplomacy_policy_replies_to_visible_talk_during_discussion_phase() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="trader")
    state.known_entities[(100, 100)] = DiplomacyEntity(
        type="reactor_station",
        position=(100, 100),
        inventory={},
        last_seen_step=0,
    )
    obs = DiplomacyObservation(
        position=(100, 100),
        inventory={"country_a": 1, "intel": 1},
        global_obs={"campaign_year": 1901, "season_spring": 1, "phase_discussion": 1},
        visible_entities={},
        visible_talk=(DiplomacyVisibleTalk(agent_id=1, text="B: treaty?", remaining_steps=3),),
    )
    brain._parse_observation = lambda _raw, _state: obs  # type: ignore[method-assign]

    action, state = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)

    assert action.name in env_info.action_names
    assert action.talk == "A: heard B. I will move on B."
    assert state.last_sent_talk_step == 1
    assert state.discussion_messages_sent == 1
    assert state.post_discussion_target == "country_b_hub"
    assert brain._infos["visible_talk_count"] == 1


def test_diplomacy_policy_routes_discussion_target_before_supply_centers() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.post_discussion_target = "country_b_hub"
    state.known_entities[(102, 100)] = DiplomacyEntity(
        type="supply_center",
        position=(102, 100),
        inventory={"country_b": 1},
        last_seen_step=0,
    )

    target = brain._choose_target_type(
        DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1, "influence": 1},
            global_obs={"season_fall": 1, "phase_orders": 1},
            visible_entities={},
        ),
        state,
    )

    assert target == "country_b_hub"


def test_diplomacy_policy_surfaces_visible_talk_in_infos() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    brain = DiplomacyBrain(env_info, agent_id=0)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.known_entities[(100, 100)] = DiplomacyEntity(
        type="reactor_station",
        position=(100, 100),
        inventory={},
        last_seen_step=0,
    )
    obs = DiplomacyObservation(
        position=(100, 100),
        inventory={"country_a": 1},
        global_obs={"campaign_year": 1901, "season_spring": 1, "phase_discussion": 1},
        visible_entities={},
        visible_talk=(DiplomacyVisibleTalk(agent_id=7, text="B: moving north frontier", remaining_steps=4),),
    )
    brain._parse_observation = lambda _raw, _state: obs  # type: ignore[method-assign]

    action, _ = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)

    assert action.talk == "A: heard B. I will move on B."
    assert brain._infos["visible_talk_count"] == 1
    assert brain._infos["latest_visible_talk"] == "B: moving north frontier"
    assert brain._infos["latest_visible_talk_agent_id"] == 7


def test_diplomacy_openai_controller_parses_summit_directive() -> None:
    response_text = '{"talk":"A: B take west. I will carry terms to C.","post_discussion_target":"country_c_hub"}'
    controller = DiplomacySummitOpenAIController(
        client=_FakeOpenAIClient(response_text),
        model="fake",
    )
    directive = controller.summit_directive(
        agent_id=0,
        home_country="country_a",
        style="diplomat",
        obs=DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1, "intel": 1},
            global_obs={"campaign_year": 1901, "season_spring": 1, "phase_discussion": 1},
            visible_entities={},
        ),
        state=DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat"),
    )

    assert directive.talk == "A: B take west. I will carry terms to C."
    assert directive.post_discussion_target == "country_c_hub"


def test_diplomacy_anthropic_controller_parses_summit_directive() -> None:
    controller = DiplomacySummitAnthropicController(
        client=_FakeAnthropicClient(
            '{"talk":"A: hold west and I will carry terms to B.","post_discussion_target":"country_b_hub"}'
        ),
        model="fake",
    )
    directive = controller.summit_directive(
        agent_id=0,
        home_country="country_a",
        style="diplomat",
        obs=DiplomacyObservation(
            position=(100, 100),
            inventory={"country_a": 1, "intel": 1},
            global_obs={"campaign_year": 1901, "season_spring": 1, "phase_discussion": 1},
            visible_entities={},
        ),
        state=DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat"),
    )

    assert directive.talk == "A: hold west and I will carry terms to B."
    assert directive.post_discussion_target == "country_b_hub"


def test_openai_diplomacy_brain_uses_llm_summit_talk_and_target_once_per_discussion_window() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    fake_client = _FakeOpenAIClient(
        '{"talk":"A: B take west. I will carry terms to C.","post_discussion_target":"country_c_hub"}'
    )
    controller = DiplomacySummitOpenAIController(client=fake_client, model="fake")
    brain = LLMDiplomacyBrain(env_info, agent_id=0, summit_controller=controller)
    state = DiplomacyAgentState(agent_id=0, assigned_country="country_a", style="diplomat")
    state.known_entities[(100, 100)] = DiplomacyEntity(
        type="reactor_station",
        position=(100, 100),
        inventory={},
        last_seen_step=0,
    )
    obs = DiplomacyObservation(
        position=(100, 100),
        inventory={"country_a": 1, "intel": 1},
        global_obs={"campaign_year": 1901, "season_spring": 1, "phase_discussion": 1},
        visible_entities={},
        visible_talk=(DiplomacyVisibleTalk(agent_id=1, text="B: I can hold west.", remaining_steps=5),),
    )
    brain._parse_observation = lambda _raw, _state: obs  # type: ignore[method-assign]

    first_action, state = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)
    second_action, state = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)

    assert first_action.name in env_info.action_names
    assert first_action.talk == "A: B take west. I will carry terms to C."
    assert state.post_discussion_target == "country_c_hub"
    assert brain._infos["discussion_target"] == "country c hub"
    assert brain._infos["discussion_source"] == "llm"
    assert second_action.talk is None
    assert len(fake_client.chat.completions.calls) == 1


def test_openai_diplomacy_policy_builds_agents_with_fake_client() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    policy = OpenAIDiplomacyPolicy(
        env_info,
        model="fake",
        client=_FakeOpenAIClient('{"talk":"A: summit on B first.","post_discussion_target":"country_b_hub"}'),
    )

    action = policy.agent_policy(0).step(AgentObservation(agent_id=0, tokens=[]))

    assert action.name in env_info.action_names


def test_anthropic_diplomacy_policy_builds_agents_with_fake_client() -> None:
    env = make_game("diplomacy", num_agents=2, max_steps=40, variants=["discussion_sessions"])
    env_info = PolicyEnvInterface.from_mg_cfg(env)
    policy = AnthropicDiplomacyPolicy(
        env_info,
        model="fake",
        client=_FakeAnthropicClient('{"talk":"A: summit on C first.","post_discussion_target":"country_c_hub"}'),
    )

    action = policy.agent_policy(0).step(AgentObservation(agent_id=0, tokens=[]))

    assert action.name in env_info.action_names
