from __future__ import annotations

from mettagrid_sdk.sdk import (
    ActionCatalog,
    ActionDescriptor,
    ActionOutcome,
    GridPosition,
    KnownWorldState,
    LogRecord,
    MacroDirective,
    MemoryRecord,
    MettagridSDK,
    MettagridState,
    ReviewRequest,
    SelfState,
    SemanticEntity,
    SemanticEvent,
    StateHelperCatalog,
    TeamMemberSummary,
    TeamSummary,
)
from mettagrid_sdk.test_support import LogStub, MemoryStub, PlanStub

from mettagrid.sdk.agent import GridPosition as CanonicalGridPosition
from mettagrid.sdk.agent import MemoryRecord as CanonicalMemoryRecord


def test_mettagrid_sdk_contracts_hold_semantic_state() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-1",
            entity_type="self",
            position=GridPosition(x=3, y=-1),
            labels=["aligner", "friendly"],
            role="aligner",
            attributes={"agent_id": 1},
            inventory={"heart": 1, "influence": 2},
            status=["ready_to_capture"],
        ),
        visible_entities=[
            SemanticEntity(
                entity_id="junction-7",
                entity_type="junction",
                position=GridPosition(x=5, y=-1),
                labels=["neutral"],
                attributes={"owner": "neutral"},
            )
        ],
        known_world=KnownWorldState(frontier_regions=["east_lane"], explored_regions=["spawn"]),
        team_summary=TeamSummary(
            team_id="aligned",
            members=[
                TeamMemberSummary(
                    entity_id="agent-2",
                    role="miner",
                    position=GridPosition(x=0, y=0),
                    status=["collecting"],
                )
            ],
            shared_objectives=["capture_more_junctions"],
        ),
        recent_events=[
            SemanticEvent(
                event_id="evt-1",
                event_type="heart_acquired",
                step=12,
                location=GridPosition(x=3, y=-1),
                importance=0.9,
                summary="Agent picked up a heart.",
            )
        ],
    )

    actions = ActionCatalog(
        [
            ActionDescriptor(
                name="pickup_heart",
                description="Acquire a heart from the nearest valid site.",
                preconditions=["adjacent_to_heart_source"],
                terminal_reasons=["success", "no_heart_available"],
            )
        ]
    )
    memory = MemoryStub()
    log = LogStub()
    sdk = MettagridSDK(
        state=state,
        actions=actions,
        helpers=StateHelperCatalog(state),
        memory=memory,
        log=log,
    )

    sdk.log.write(LogRecord(level="info", message="phase1-smoke"))

    assert sdk.state.game == "cogsguard"
    assert sdk.actions.list_actions()[0].name == "pickup_heart"
    assert sdk.helpers.agent_id() == 1
    assert sdk.helpers.shared_objectives() == ["capture_more_junctions"]
    assert sdk.memory.recent_records()[0].record_id == "evt-1"
    assert sdk.memory.read_scratchpad() == "Hold the east lane."
    assert log.records[0].message == "phase1-smoke"


def test_sdk_supports_review_requests_and_mutable_scratchpad() -> None:
    memory = MemoryStub()
    log = LogStub()
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-1",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 1},
        ),
        team_summary=TeamSummary(shared_objectives=["capture_more_junctions"], team_id="cogs"),
    )
    sdk = MettagridSDK(
        state=state,
        actions=ActionCatalog([]),
        helpers=StateHelperCatalog(state),
        memory=memory,
        log=log,
    )

    sdk.memory.append_scratchpad("\nAvoid overcommitting without hearts.")
    sdk.log.write(
        LogRecord(
            level="warning",
            message="Enemy appeared in the east lane.",
            review=ReviewRequest(
                trigger_name="enemy_lane_seen",
                prompt="Enemy appeared in the east lane.",
                target="memory",
            ),
        )
    )

    assert "Avoid overcommitting" in sdk.memory.read_scratchpad()
    assert log.records[0].review is not None
    assert log.records[0].review.target == "memory"


def test_sdk_exposes_scratchpad_helpers() -> None:
    memory = MemoryStub()
    plan = PlanStub()
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-1",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 1},
        ),
    )
    sdk = MettagridSDK(
        state=state,
        actions=ActionCatalog([]),
        helpers=StateHelperCatalog(state),
        memory=memory,
        log=LogStub(),
        plan=plan,
    )

    assert sdk.scratchpad == "Hold the east lane."
    assert sdk.read_scratchpad() == "Hold the east lane."
    assert sdk.read_plan() == "# Plan\n- Hold the east lane"

    sdk.replace_scratchpad("Phase: bootstrap")
    sdk.append_scratchpad("\nKeep mining carbon.")
    sdk.replace_plan("# Plan\n- Bootstrap hearts")
    sdk.append_plan("\n- Rotate into aligners")

    assert memory.read_scratchpad() == "Phase: bootstrap\nKeep mining carbon."
    assert plan.read_plan() == "# Plan\n- Bootstrap hearts\n- Rotate into aligners"


def test_action_outcome_tracks_terminal_reason() -> None:
    outcome = ActionOutcome(
        action="capture_neutral_junction",
        success=False,
        reason="missing_heart",
        step_started=20,
        step_finished=24,
        evidence=["inventory.heart=0", "junction.owner=neutral"],
    )

    assert outcome.reason == "missing_heart"
    assert outcome.step_finished == 24


def test_log_record_can_carry_a_typed_review_request() -> None:
    record = LogRecord(
        level="warning",
        message="Still mining the same extractor after repeated stalls.",
        step=24,
        review=ReviewRequest(
            trigger_name="extractor_fixation",
            prompt="Rewrite the opening so the cog changes focus or phase.",
            target="policy",
        ),
        data={"subtask": "mine_germanium"},
    )

    assert record.review is not None
    assert record.review.trigger_name == "extractor_fixation"
    assert record.data["subtask"] == "mine_germanium"


def test_macro_directive_tracks_high_level_overrides() -> None:
    directive = MacroDirective(
        role="miner",
        resource_bias="oxygen",
        objective="resource_coverage",
        talk="Hold east junction.",
        note="opening coverage",
        metadata={"phase": "opening"},
    )

    assert directive.role == "miner"
    assert directive.resource_bias == "oxygen"
    assert directive.talk == "Hold east junction."
    assert directive.is_empty() is False


def test_sdk_reexports_share_identity_with_canonical_agent_sdk() -> None:
    assert GridPosition is CanonicalGridPosition
    assert MemoryRecord is CanonicalMemoryRecord


def test_state_helper_catalog_exposes_team_and_agent_state() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-3",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 3, "lane": "west"},
        ),
        team_summary=TeamSummary(
            team_id="cogs",
            shared_inventory={"carbon": 4},
            shared_objectives=["seen_resource:carbon", "missing_resource:oxygen", "phase:opening"],
        ),
    )
    helpers = StateHelperCatalog(state)

    assert helpers.agent_id() == 3
    assert helpers.shared_inventory() == {"carbon": 4}
    assert helpers.shared_objectives() == ["seen_resource:carbon", "missing_resource:oxygen", "phase:opening"]
    assert helpers.seen_resources() == ["carbon"]
    assert helpers.missing_resources() == ["oxygen"]
    assert helpers.self_attribute("lane") == "west"
    assert helpers.position() == (0, 0)
    assert helpers.visible_entity_counts() == {}
    assert helpers.recent_event_types() == []
    assert "visible_entity_counts" in helpers.render_capability_summary()
    assert "current_objectives" not in helpers.render_capability_summary()


def test_state_helper_catalog_surfaces_talking_entities() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-3",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 3},
        ),
        visible_entities=[
            SemanticEntity(
                entity_id="agent-1",
                entity_type="agent",
                position=GridPosition(x=2, y=0),
                labels=["agent", "friendly", "talking"],
                attributes={"agent_id": 1, "talk_text": "Scout east extractor.", "talk_remaining_steps": 42},
            ),
            SemanticEntity(
                entity_id="agent-2",
                entity_type="agent",
                position=GridPosition(x=1, y=0),
                labels=["agent", "friendly", "talking"],
                attributes={"agent_id": 2, "talk_text": "Acknowledged. Holding west.", "talk_remaining_steps": 17},
            ),
        ],
    )
    helpers = StateHelperCatalog(state)

    talking_entities = helpers.visible_entities(entity_type="agent", label="talking")
    assert [entity.attributes["agent_id"] for entity in talking_entities] == [1, 2]
    assert talking_entities[1].attributes["talk_text"] == "Acknowledged. Holding west."
    assert "talking" in helpers.render_capability_summary()


def test_state_helper_catalog_summarizes_visible_entities_and_recent_events() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-3",
            entity_type="agent",
            position=GridPosition(x=4, y=-2),
            attributes={"agent_id": 3},
        ),
        visible_entities=[
            SemanticEntity(
                entity_id="junction-1",
                entity_type="junction",
                position=GridPosition(x=1, y=0),
                labels=["neutral"],
                attributes={},
            ),
            SemanticEntity(
                entity_id="junction-2",
                entity_type="junction",
                position=GridPosition(x=2, y=0),
                labels=["enemy"],
                attributes={},
            ),
            SemanticEntity(
                entity_id="hub-1",
                entity_type="hub",
                position=GridPosition(x=0, y=1),
                labels=["friendly"],
                attributes={},
            ),
        ],
        recent_events=[
            SemanticEvent(
                event_id="evt-1",
                event_type="enemy_seen",
                step=10,
                location=GridPosition(x=1, y=0),
                importance=0.8,
                summary="Enemy appeared.",
            ),
            SemanticEvent(
                event_id="evt-2",
                event_type="enemy_seen",
                step=11,
                location=GridPosition(x=2, y=0),
                importance=0.7,
                summary="Enemy remained visible.",
            ),
            SemanticEvent(
                event_id="evt-3",
                event_type="heart_acquired",
                step=12,
                location=GridPosition(x=4, y=-2),
                importance=0.9,
                summary="Heart acquired.",
            ),
        ],
    )

    helpers = StateHelperCatalog(state)

    assert helpers.position() == (4, -2)
    assert helpers.visible_entity_counts() == {"hub": 1, "junction": 2}
    assert helpers.recent_event_types() == ["enemy_seen", "heart_acquired"]


def test_state_helper_catalog_exposes_visible_entity_queries() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-3",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 3},
        ),
        visible_entities=[
            SemanticEntity(
                entity_id="junction-1",
                entity_type="junction",
                position=GridPosition(x=1, y=0),
                labels=["neutral"],
                attributes={"owner": "neutral"},
            ),
            SemanticEntity(
                entity_id="junction-2",
                entity_type="junction",
                position=GridPosition(x=3, y=0),
                labels=["enemy"],
                attributes={"owner": "clips"},
            ),
            SemanticEntity(
                entity_id="hub-1",
                entity_type="hub",
                position=GridPosition(x=0, y=2),
                labels=["friendly"],
                attributes={"owner": "cogs"},
            ),
        ],
    )

    helpers = StateHelperCatalog(state)

    assert [entity.entity_id for entity in helpers.visible_entities(entity_type="junction")] == [
        "junction-1",
        "junction-2",
    ]
    assert helpers.visible_entity_ids(label="neutral") == ["junction-1"]
    assert helpers.visible_entity_ids(max_distance=2) == ["junction-1", "hub-1"]
    assert helpers.entity_by_id("hub-1") is not None
    assert helpers.entity_by_id("missing") is None
    assert helpers.distance_to_entity("junction-2") == 3
    assert helpers.distance_to_entity("missing") is None
    enemy_junction = helpers.nearest_visible_entity(entity_type="junction", label="enemy")
    assert enemy_junction is not None
    assert enemy_junction.entity_id == "junction-2"
    assert helpers.nearest_visible_entity(entity_type="extractor") is None
    assert "nearest_visible_entity" in helpers.render_capability_summary()


def test_state_helper_catalog_visible_entities_support_generated_policy_item_access() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-3",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"agent_id": 3},
        ),
        visible_entities=[
            SemanticEntity(
                entity_id="junction-1",
                entity_type="junction",
                position=GridPosition(x=1, y=-2),
                labels=["neutral"],
                attributes={"owner": "neutral"},
            )
        ],
    )

    helpers = StateHelperCatalog(state)
    junction = helpers.nearest_visible_entity(entity_type="junction", label="neutral")

    assert junction is not None
    assert helpers.visible_entities(entity_type="junction")[0]["entity_id"] == "junction-1"
    assert junction["position"]["x"] == 1
    assert junction["position"]["y"] == -2
    assert junction["position"][0] == 1
    assert junction["position"][1] == -2
    assert junction["attributes"]["owner"] == "neutral"


def test_state_helper_catalog_defaults_missing_agent_id_to_zero() -> None:
    state = MettagridState(
        game="cogsguard",
        self_state=SelfState(
            entity_id="agent-x",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
        ),
    )

    assert StateHelperCatalog(state).agent_id() == 0
