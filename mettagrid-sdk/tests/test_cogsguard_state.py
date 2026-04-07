from __future__ import annotations

import pytest
from mettagrid_sdk.games.cogsguard import (
    COGSGUARD_BOOTSTRAP_HUB_OFFSETS,
    COGSGUARD_GEAR_COSTS,
    COGSGUARD_JUNCTION_ALIGN_DISTANCE,
    COGSGUARD_ROLE_NAMES,
    CogsguardStateAdapter,
)
from mettagrid_sdk.runtime.observation import ObservationEnvelope

from mettagrid.simulator import Location, VisibleTalk
from mettagrid.simulator.simulator import Simulation


def test_cogsguard_state_adapter_extracts_semantic_state(cogsguard_case) -> None:
    state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                inventory={"energy": 80, "heart": 1, "aligner": 1, "carbon": 34, "carbon:p1": 1},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(
                col_offset=2,
                tags=("type:hub", "team:cogs", "net:cogs"),
                features={"inv:oxygen": 24},
            ),
            *cogsguard_case.cell(row_offset=-2, tags=("type:junction",)),
            *cogsguard_case.cell(row_offset=1, tags=("type:aligner",)),
            *cogsguard_case.cell(
                col_offset=-2,
                tags=("type:agent", "team:clips"),
                features={"inv:scrambler": 1, "inv:heart": 1, "agent_id": 3},
            ),
            *cogsguard_case.cell(
                row_offset=1,
                col_offset=-1,
                tags=("type:agent", "team:cogs"),
                features={"inv:miner": 1, "agent_id": 2},
            ),
            cogsguard_case.token("team:oxygen", 200, is_global=True),
            cogsguard_case.token("team:carbon", 12, is_global=True),
        ],
        step=9,
    )

    assert state.step == 9
    assert state.self_state.position.x == 0
    assert state.self_state.position.y == 0
    assert state.self_state.role == "aligner"
    assert state.self_state.inventory["carbon"] == 290
    assert "has_heart" in state.self_state.status
    assert state.team_summary is not None
    assert state.team_summary.team_id == "cogs"
    assert state.team_summary.shared_inventory["oxygen"] == 200

    entity_types = {entity.entity_type for entity in state.visible_entities}
    assert "hub" in entity_types
    assert "junction" in entity_types
    assert "aligner" in entity_types
    assert "agent" in entity_types

    hub = next(entity for entity in state.visible_entities if entity.entity_type == "hub")
    assert hub.position.x == 2
    assert hub.attributes["owner"] == "cogs"
    assert "friendly" in hub.labels

    junction = next(entity for entity in state.visible_entities if entity.entity_type == "junction")
    assert "neutral" in junction.labels

    enemy = next(
        entity
        for entity in state.visible_entities
        if entity.entity_type == "agent" and entity.attributes.get("team") == "clips"
    )
    assert enemy.attributes["role"] == "scrambler"
    assert "enemy" in enemy.labels

    teammate = next(member for member in state.team_summary.members if member.entity_id == "agent-2")
    assert teammate.role == "miner"


def test_cogsguard_state_adapter_handles_live_observation(cogsguard_env_info) -> None:
    make_cogsguard_mission = pytest.importorskip(
        "cogames.games.cogs_vs_clips.missions.machina_1"
    ).make_cogsguard_mission
    mission = make_cogsguard_mission(num_agents=4, max_steps=10)
    sim = Simulation(mission.make_env())
    adapter = CogsguardStateAdapter()

    state = adapter.build_state(
        ObservationEnvelope(
            raw_observation=sim.agent(0).observation,
            policy_env_info=cogsguard_env_info,
            step=1,
        )
    )

    assert state.game == "cogsguard"
    assert state.self_state.inventory["energy"] == 100
    assert state.team_summary is not None
    assert state.team_summary.team_id == "cogs"


def test_cogsguard_state_adapter_projects_visible_talk(cogsguard_case) -> None:
    state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                inventory={"energy": 100},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(
                col_offset=1,
                tags=("type:agent", "team:cogs"),
                features={"agent_id": 2, "inv:miner": 1},
            ),
        ],
        step=4,
        talk=[
            VisibleTalk(
                agent_id=2,
                text="Hold west junction.",
                location=Location(
                    row=cogsguard_case.policy_env_info.obs_height // 2,
                    col=cogsguard_case.policy_env_info.obs_width // 2 + 1,
                ),
                remaining_steps=37,
            )
        ],
    )

    talking_agent = next(entity for entity in state.visible_entities if entity.entity_id == "agent-2")
    assert "talking" in talking_agent.labels
    assert talking_agent.attributes["talk_text"] == "Hold west junction."
    assert talking_agent.attributes["talk_remaining_steps"] == 37


def test_cogsguard_state_adapter_tolerates_visible_agents_without_agent_id(cogsguard_case) -> None:
    state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                agent_id=7,
                inventory={"energy": 100},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(
                col_offset=1,
                tags=("team:clips", "type:agent"),
                features={"inv:energy": 100},
            ),
        ],
        step=4,
        agent_id=7,
    )

    enemy = next(entity for entity in state.visible_entities if entity.entity_type == "agent")
    assert enemy.entity_id == "agent@1,0"
    assert enemy.attributes["role"] == "unknown"
    assert "enemy" in enemy.labels


def test_cogsguard_state_adapter_backfills_agent_identity_for_position_matched_talk(
    cogsguard_case,
) -> None:
    state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                agent_id=7,
                inventory={"energy": 100},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(
                col_offset=1,
                tags=("team:cogs", "type:agent"),
                features={"inv:miner": 1},
            ),
        ],
        step=4,
        agent_id=7,
        talk=[
            VisibleTalk(
                agent_id=2,
                text="Hold west junction.",
                location=Location(
                    row=cogsguard_case.policy_env_info.obs_height // 2,
                    col=cogsguard_case.policy_env_info.obs_width // 2 + 1,
                ),
                remaining_steps=37,
            )
        ],
    )

    talking_agent = next(entity for entity in state.visible_entities if entity.entity_id == "agent-2")
    assert talking_agent.attributes["agent_id"] == 2
    assert talking_agent.attributes["talk_text"] == "Hold west junction."
    assert "talking" in talking_agent.labels


def test_cogsguard_state_adapter_preserves_extractor_features(cogsguard_case) -> None:
    state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                inventory={"energy": 100},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(col_offset=1, tags=("type:carbon_extractor",)),
        ],
        step=4,
    )

    extractor = next(entity for entity in state.visible_entities if entity.entity_type == "carbon_extractor")
    assert extractor.entity_type == "carbon_extractor"


def test_cogsguard_state_adapter_exposes_freeze_status(cogsguard_case) -> None:
    state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(features={"agent:frozen": 2}),
            *cogsguard_case.cell(
                col_offset=1,
                tags=("team:clips", "type:agent"),
                features={"agent_id": 3, "agent:frozen": 1},
            ),
        ],
        step=4,
    )

    assert "frozen" in state.self_state.status
    assert state.self_state.attributes["frozen"] is True
    assert state.self_state.attributes["freeze_remaining"] == 2

    enemy = next(entity for entity in state.visible_entities if entity.entity_type == "agent")
    assert enemy.attributes["frozen"] is True
    assert enemy.attributes["freeze_remaining"] == 1


def test_cogsguard_public_constants_capture_shared_mechanics() -> None:
    assert COGSGUARD_ROLE_NAMES == ("miner", "aligner", "scrambler", "scout")
    assert COGSGUARD_GEAR_COSTS["aligner"]["carbon"] == 3
    assert COGSGUARD_BOOTSTRAP_HUB_OFFSETS[5] == (-3, 0)
    assert COGSGUARD_JUNCTION_ALIGN_DISTANCE == 15
