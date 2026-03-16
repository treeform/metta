from __future__ import annotations


def test_cogsguard_state_adapter_returns_semantic_state(cogsguard_case) -> None:
    state = cogsguard_case.state(cogsguard_case.self_agent(features={"agent:group": 0}), step=1)

    assert state.game == "cogsguard"
    assert state.self_state.entity_type == "agent"
