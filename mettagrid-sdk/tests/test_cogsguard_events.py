from __future__ import annotations

from mettagrid_sdk.games.cogsguard import CogsguardEventExtractor


def test_cogsguard_event_extractor_emits_inventory_and_visibility_events(cogsguard_case) -> None:
    extractor = CogsguardEventExtractor()

    previous_state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                inventory={"energy": 90, "aligner": 1},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(row_offset=-2, tags=("type:junction",)),
        ],
        step=7,
    )
    current_state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(
                inventory={"energy": 85, "heart": 1, "aligner": 1},
                features={"agent:group": 0},
            ),
            *cogsguard_case.cell(row_offset=-2, tags=("type:junction", "team:cogs")),
            *cogsguard_case.cell(
                col_offset=-2,
                tags=("type:agent", "team:clips"),
                features={"inv:scrambler": 1, "agent_id": 9},
            ),
        ],
        step=8,
    )

    event_types = {event.event_type for event in extractor.extract_events(previous_state, current_state)}

    assert "heart_acquired" in event_types
    assert "extractor_seen" not in event_types
    assert "gear_lost" not in event_types
    assert "enemy_seen" in event_types
    assert "junction_owner_changed" in event_types


def test_cogsguard_event_extractor_tracks_junction_across_self_movement(cogsguard_case) -> None:
    extractor = CogsguardEventExtractor()

    previous_state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(),
            cogsguard_case.token("lp:east", 10, is_global=True),
            *cogsguard_case.cell(col_offset=2, tags=("type:junction", "team:clips")),
        ],
        step=10,
    )
    current_state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(),
            cogsguard_case.token("lp:east", 11, is_global=True),
            *cogsguard_case.cell(col_offset=1, tags=("type:junction", "team:cogs")),
        ],
        step=11,
    )

    events = extractor.extract_events(previous_state, current_state)

    assert any(event.event_type == "junction_owner_changed" for event in events)


def test_cogsguard_event_extractor_tolerates_visible_enemy_without_team_attribute(cogsguard_case) -> None:
    extractor = CogsguardEventExtractor()

    previous_state = cogsguard_case.state(cogsguard_case.self_agent(), step=7)
    current_state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(),
            *cogsguard_case.cell(col_offset=-2, tags=("type:agent",), features={"agent_id": 9}),
        ],
        step=8,
    )

    events = extractor.extract_events(previous_state, current_state)

    assert any(event.event_type == "enemy_seen" for event in events)


def test_cogsguard_event_extractor_emits_loss_and_discovery_events(cogsguard_case) -> None:
    extractor = CogsguardEventExtractor()

    previous_state = cogsguard_case.state(
        [*cogsguard_case.self_agent(inventory={"heart": 1, "aligner": 1})],
        step=12,
    )
    current_state = cogsguard_case.state(
        [
            *cogsguard_case.self_agent(),
            *cogsguard_case.cell(row_offset=-1, tags=("type:carbon_extractor",)),
            *cogsguard_case.cell(col_offset=1, tags=("type:junction",)),
        ],
        step=13,
    )

    event_types = {event.event_type for event in extractor.extract_events(previous_state, current_state)}

    assert "heart_lost" in event_types
    assert "gear_lost" in event_types
    assert "extractor_seen" in event_types
    assert "neutral_junction_seen" in event_types
