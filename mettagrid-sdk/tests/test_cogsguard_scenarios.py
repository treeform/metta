from __future__ import annotations

from mettagrid_sdk.games.cogsguard import CogsguardScenarioBuilder, CogsguardScenarioPresets


def test_cogsguard_scenario_builder_constructs_semantic_states() -> None:
    builder = CogsguardScenarioBuilder()
    enemy_extractor = builder.extractor(resource="oxygen", x=8, y=9, friendly=False)
    state = builder.state(
        step=8,
        role="aligner",
        heart=1,
        position=(2, 0),
        shared_inventory={"heart": 0},
        visible_entities=[
            builder.friendly_hub(),
            builder.neutral_junction(),
            builder.extractor(resource="oxygen", x=2, y=1),
            builder.friendly_agent(entity_id="agent-2", x=1, y=0, role="miner", resources={"oxygen": 5}),
        ],
    )

    assert state.step == 8
    assert state.self_state.role == "aligner"
    assert state.self_state.inventory["heart"] == 1
    assert "has_heart" in state.self_state.status
    assert state.team_summary is not None
    assert state.team_summary.shared_inventory["carbon"] == 10
    assert state.team_summary.shared_inventory["heart"] == 0
    assert any(entity.entity_id == "hub@0,1" for entity in state.visible_entities)
    assert any(entity.entity_id == "junction@1,0" for entity in state.visible_entities)
    assert builder.friendly_hub(x=2, y=3).attributes["team"] == "cogs"
    assert builder.neutral_junction(x=4, y=5).attributes["owner"] == "neutral"
    assert builder.enemy_junction(x=6, y=7).attributes["owner"] == "clips"
    assert any(entity.entity_id == "oxygen_extractor@2,1" for entity in state.visible_entities)
    assert enemy_extractor.entity_id == "oxygen_extractor@8,9"
    assert enemy_extractor.labels == ["oxygen_extractor", "enemy"]
    teammate = next(entity for entity in state.visible_entities if entity.entity_id == "agent-2")
    assert teammate.labels == ["agent", "friendly"]
    assert teammate.attributes["role"] == "miner"
    assert teammate.attributes["agent_id"] == 2
    assert teammate.attributes["oxygen"] == 5


def test_cogsguard_scenario_presets_expose_role_workflows() -> None:
    aligner = CogsguardScenarioPresets.aligner_heart_capture()
    miner = CogsguardScenarioPresets.miner_gather_and_deposit()
    scrambler = CogsguardScenarioPresets.scrambler_neutralize_enemy_junction()

    assert aligner.name == "aligner-heart-capture"
    assert [state.self_state.inventory["heart"] for state in aligner.states] == [0, 1]
    assert miner.name == "miner-gather-deposit"
    assert miner.states[1].self_state.inventory["oxygen"] == 40
    assert miner.states[2].self_state.inventory.get("oxygen", 0) == 0
    assert miner.states[2].team_summary is not None
    assert miner.states[2].team_summary.shared_inventory["oxygen"] == 50
    assert scrambler.name == "scrambler-neutralize"
    assert [state.self_state.inventory["heart"] for state in scrambler.states] == [0, 1]
