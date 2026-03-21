from __future__ import annotations

from cog_cognition.planning import HierarchicalPlanner
from cog_cognition.planning.models import AgendaPlan, SubtaskPlan
from cog_cognition.test_support import (
    build_aligner_state,
    build_state,
    enemy_agent,
    enemy_junction,
    event,
    friendly_hub,
    neutralized_junction,
)
from cog_cyborg.memory import MemoryStore
from mettagrid_sdk.sdk.state import GridPosition


def test_planner_holds_plan_until_trigger_fires() -> None:
    store = MemoryStore()
    store.append_belief(
        record_id="belief-east",
        belief_type="east_lane_contested",
        summary="East lane is contested and risky for aligners.",
        game="cogsguard",
        step=18,
        role_context="aligner",
        tags=["aligner", "east_lane", "junction"],
        importance=0.9,
        confidence=0.8,
    )
    planner = HierarchicalPlanner()

    first = planner.decide(build_aligner_state(step=20, heart=0), store, persist_store=store)
    second = planner.decide(build_aligner_state(step=21, heart=0), store, persist_store=store)

    assert first.mode == "replan"
    assert first.plan.active_subtask.kind == "acquire_heart"
    assert "East lane is contested and risky for aligners." in first.plan.notes
    assert second.mode == "continue"
    assert second.plan.agenda_id == first.plan.agenda_id
    assert [record.kind for record in store.recent_records(limit=2)] == ["belief", "plan"]


def test_planner_reacts_to_heart_acquired_and_advances_to_capture() -> None:
    store = MemoryStore()
    planner = HierarchicalPlanner()
    planner.decide(build_aligner_state(step=20, heart=0), store, persist_store=store)

    decision = planner.decide(
        build_aligner_state(
            step=21,
            heart=1,
            recent_events=[event("heart_acquired", 21, "Agent acquired a heart.", importance=0.9)],
        ),
        store,
        persist_store=store,
    )

    assert decision.mode == "replan"
    assert decision.plan.active_subtask.kind == "capture_neutral_junction"
    assert decision.plan.active_subtask.target_entity_id == "junction@1,0"
    assert any(trigger.trigger_type == "heart_acquired" for trigger in decision.triggers)


def test_planner_uses_beliefs_to_choose_safer_frontier() -> None:
    store = MemoryStore()
    store.append_belief(
        record_id="belief-east",
        belief_type="east_lane_contested",
        summary="East lane is currently contested.",
        game="cogsguard",
        step=30,
        role_context="scout",
        tags=["east_lane", "scout"],
        importance=0.85,
        confidence=0.7,
    )
    planner = HierarchicalPlanner()

    decision = planner.decide(
        build_state(
            step=31,
            role="scout",
            heart=0,
            frontier_regions=["east_lane", "west_lane"],
        ),
        store,
        persist_store=store,
    )

    assert decision.plan.active_subtask.kind == "explore_frontier"
    assert "west_lane" in decision.plan.active_subtask.target_tags
    assert "East lane is currently contested." in decision.plan.notes


def test_planner_reacts_to_enemy_sighting_for_scout() -> None:
    store = MemoryStore()
    planner = HierarchicalPlanner()
    planner.decide(
        build_state(
            step=40,
            role="scout",
            heart=0,
            frontier_regions=["north_lane"],
        ),
        store,
        persist_store=store,
    )

    decision = planner.decide(
        build_state(
            step=41,
            role="scout",
            heart=0,
            frontier_regions=["north_lane"],
            visible_entities=[enemy_agent()],
            recent_events=[event("enemy_seen", 41, "Enemy agent became visible.", x=2, y=0)],
        ),
        store,
        persist_store=store,
    )

    assert decision.mode == "replan"
    assert decision.plan.active_subtask.kind == "shadow_enemy"
    assert any(trigger.trigger_type == "enemy_seen" for trigger in decision.triggers)


def test_planner_replans_after_neutralizing_enemy_junction() -> None:
    store = MemoryStore()
    planner = HierarchicalPlanner()

    first = planner.decide(
        build_state(
            step=50,
            role="scrambler",
            heart=1,
            visible_entities=[friendly_hub(), enemy_junction()],
        ),
        store,
        persist_store=store,
    )
    second = planner.decide(
        build_state(
            step=51,
            role="scrambler",
            heart=1,
            visible_entities=[friendly_hub(), neutralized_junction()],
        ),
        store,
        persist_store=store,
    )

    assert first.plan.active_subtask.kind == "neutralize_enemy_junction"
    assert second.mode == "replan"
    assert second.plan.active_subtask.kind == "regroup_at_hub"
    assert any(trigger.trigger_type == "subtask_completed" for trigger in second.triggers)


def test_planner_pressure_completion_handles_missing_team_summary() -> None:
    store = MemoryStore()
    planner = HierarchicalPlanner()

    first = planner.decide(
        build_state(
            step=60,
            role="scrambler",
            heart=0,
            visible_entities=[enemy_agent()],
        ),
        store,
        persist_store=store,
    )
    second = planner.decide(
        build_state(
            step=61,
            role="scrambler",
            heart=0,
            visible_entities=[],
            team_id=None,
        ),
        store,
        persist_store=store,
    )

    assert first.plan.active_subtask.kind == "pressure_enemy_lane"
    assert second.mode == "replan"
    assert second.plan.active_subtask.kind == "survey_visible_region"
    assert any(trigger.trigger_type == "subtask_completed" for trigger in second.triggers)


def test_agenda_plan_renders_plan_markdown() -> None:
    plan = AgendaPlan(
        agenda_id="agenda-1",
        summary="Capture east junction",
        role_context="aligner",
        created_step=20,
        updated_step=21,
        active_subtask=SubtaskPlan(
            subtask_id="subtask-1",
            kind="capture_neutral_junction",
            summary="Take the east neutral junction",
            target_entity_id="junction@1,0",
            target_owner="neutral",
            target_position=GridPosition(x=1, y=0),
            target_tags=["east_lane", "junction"],
            success_conditions=["junction becomes friendly"],
            failure_conditions=["enemy_seen"],
        ),
        supporting_memory_ids=["belief-east"],
        notes=["Lane is currently quiet."],
    )

    markdown = plan.as_plan_markdown()

    assert "# Plan: Capture east junction" in markdown
    assert "- target_owner: neutral" in markdown
    assert "- target_position: (1, 0)" in markdown
    assert "## Success Conditions" in markdown
    assert "- belief-east" in markdown
