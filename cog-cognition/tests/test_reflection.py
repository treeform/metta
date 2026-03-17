from __future__ import annotations

from cog_cognition.planning import HierarchicalPlanner
from cog_cognition.reflection import ReflectionEngine
from cog_cognition.test_support import append_event, build_state, friendly_hub
from cog_cyborg.memory import MemoryStore


def test_reflection_synthesizes_lane_contested_belief_from_repeated_enemy_pressure() -> None:
    store = MemoryStore()
    append_event(
        store,
        record_id="evt-1",
        event_type="enemy_seen",
        summary="Enemy scrambler seen on the east lane.",
        step=10,
        tags=["aligner", "east_lane", "junction"],
        importance=0.8,
    )
    append_event(
        store,
        record_id="evt-2",
        event_type="junction_owner_changed",
        summary="East lane junction flipped to clips.",
        step=11,
        tags=["aligner", "east_lane", "junction"],
        importance=0.85,
    )

    created = ReflectionEngine().reflect(
        build_state(step=12, role="aligner", visible_entities=[friendly_hub()]),
        store,
    )

    assert len(created) == 1
    belief = created[0]
    assert belief.belief_type == "lane_contested"
    assert belief.region_id == "east_lane"
    assert belief.evidence_ids == ["evt-1", "evt-2"]


def test_reflection_synthesizes_aligner_requires_heart_belief() -> None:
    store = MemoryStore()
    append_event(
        store,
        record_id="evt-10",
        event_type="capture_failed_no_heart",
        summary="Aligner failed to capture without a heart.",
        step=20,
        tags=["aligner", "heart", "junction"],
        importance=0.8,
        role_context="aligner",
    )
    append_event(
        store,
        record_id="evt-11",
        event_type="capture_failed_no_heart",
        summary="Another aligner capture failed because no heart was carried.",
        step=21,
        tags=["aligner", "heart", "junction"],
        importance=0.9,
        role_context="aligner",
    )

    created = ReflectionEngine().reflect(
        build_state(step=22, role="aligner", visible_entities=[friendly_hub()]),
        store,
    )

    assert len(created) == 1
    belief = created[0]
    assert belief.belief_type == "aligner_requires_heart_before_commit"
    assert belief.role_context == "aligner"
    assert belief.evidence_ids == ["evt-10", "evt-11"]


def test_reflection_is_sparse_and_does_not_duplicate_recent_belief() -> None:
    store = MemoryStore()
    append_event(
        store,
        record_id="evt-20",
        event_type="path_blocked",
        summary="North lane path blocked.",
        step=30,
        tags=["scout", "north_lane"],
        importance=0.8,
        role_context="scout",
    )
    append_event(
        store,
        record_id="evt-21",
        event_type="region_unsafe",
        summary="North lane remains unsafe.",
        step=31,
        tags=["scout", "north_lane"],
        importance=0.9,
        role_context="scout",
    )
    first = ReflectionEngine().reflect(
        build_state(step=32, role="scout", visible_entities=[friendly_hub()]),
        store,
    )
    second = ReflectionEngine().reflect(
        build_state(step=33, role="scout", visible_entities=[friendly_hub()]),
        store,
    )

    assert len(first) == 1
    assert first[0].belief_type == "region_path_risky"
    assert second == []


def test_reflection_beliefs_feed_existing_planner() -> None:
    store = MemoryStore()
    append_event(
        store,
        record_id="evt-30",
        event_type="enemy_seen",
        summary="Enemy pressure on east lane.",
        step=40,
        tags=["scout", "east_lane"],
        importance=0.8,
        role_context="scout",
    )
    append_event(
        store,
        record_id="evt-31",
        event_type="region_unsafe",
        summary="East lane unsafe.",
        step=41,
        tags=["scout", "east_lane"],
        importance=0.85,
        role_context="scout",
    )
    ReflectionEngine().reflect(
        build_state(
            step=42,
            role="scout",
            frontier_regions=["east_lane", "west_lane"],
            visible_entities=[friendly_hub()],
        ),
        store,
    )

    decision = HierarchicalPlanner().decide(
        build_state(
            step=43,
            role="scout",
            frontier_regions=["east_lane", "west_lane"],
            visible_entities=[friendly_hub()],
        ),
        store,
    )

    assert decision.plan.active_subtask.kind == "explore_frontier"
    assert "west_lane" in decision.plan.active_subtask.target_tags
