from __future__ import annotations

from cog_cognition.evals import BehavioralScenario, InterviewProbeRequest, PlannerEvaluationHarness
from cog_cognition.evals._probe_utils import resource_total
from cog_cognition.evals.models import ScenarioResult, ScenarioStepResult
from cog_cognition.planning.models import AgendaPlan, PlannerDecision, SubtaskPlan
from cog_cognition.test_support import (
    build_state,
    enemy_junction,
    event,
    extractor,
    friendly_agent,
    friendly_hub,
    neutral_junction,
)
from cog_cyborg.memory import MemoryStore
from mettagrid_sdk.sdk import SemanticEntity
from mettagrid_sdk.sdk.state import GridPosition


def test_behavioral_scenarios_cover_role_workflows() -> None:
    store = MemoryStore()
    harness = PlannerEvaluationHarness()

    aligner = harness.run_scenario(
        BehavioralScenario(
            name="aligner-heart-capture",
            states=[
                build_state(
                    step=10,
                    role="aligner",
                    heart=0,
                    visible_entities=[friendly_hub(), neutral_junction()],
                ),
                build_state(
                    step=11,
                    role="aligner",
                    heart=1,
                    visible_entities=[friendly_hub(), neutral_junction()],
                    recent_events=[event("heart_acquired", 11, "Agent acquired a heart.")],
                ),
            ],
        ),
        store,
        persist_store=store,
    )
    miner = PlannerEvaluationHarness().run_scenario(
        BehavioralScenario(
            name="miner-gather-deposit",
            states=[
                build_state(
                    step=20,
                    role="miner",
                    heart=0,
                    visible_entities=[friendly_hub(), extractor()],
                ),
                build_state(
                    step=21,
                    role="miner",
                    heart=0,
                    extra_inventory={"oxygen": 4},
                    visible_entities=[friendly_hub(), extractor()],
                ),
            ],
        ),
        MemoryStore(),
    )
    scrambler = PlannerEvaluationHarness().run_scenario(
        BehavioralScenario(
            name="scrambler-neutralize",
            states=[
                build_state(
                    step=30,
                    role="scrambler",
                    heart=0,
                    visible_entities=[friendly_hub(), enemy_junction()],
                ),
                build_state(
                    step=31,
                    role="scrambler",
                    heart=1,
                    visible_entities=[friendly_hub(), enemy_junction()],
                    recent_events=[event("heart_acquired", 31, "Scrambler picked up a heart.")],
                ),
            ],
        ),
        MemoryStore(),
    )
    scout_store = MemoryStore()
    scout_store.append_belief(
        record_id="belief-east",
        belief_type="east_lane_contested",
        summary="East lane is contested.",
        game="cogsguard",
        step=39,
        role_context="scout",
        tags=["east_lane", "scout"],
        importance=0.9,
        confidence=0.7,
    )
    scout = PlannerEvaluationHarness().run_scenario(
        BehavioralScenario(
            name="scout-frontier-discovery",
            states=[
                build_state(
                    step=40,
                    role="scout",
                    heart=0,
                    frontier_regions=["east_lane", "west_lane"],
                )
            ],
        ),
        scout_store,
    )

    assert aligner.steps[0].decision.plan.active_subtask.kind == "acquire_heart"
    assert aligner.steps[1].decision.plan.active_subtask.kind == "capture_neutral_junction"
    assert miner.steps[0].decision.plan.active_subtask.kind == "collect_resources"
    assert miner.steps[1].decision.plan.active_subtask.kind == "deposit_resources"
    assert scrambler.steps[0].decision.plan.active_subtask.kind == "acquire_heart"
    assert scrambler.steps[1].decision.plan.active_subtask.kind == "neutralize_enemy_junction"
    assert scout.steps[0].decision.plan.active_subtask.kind == "explore_frontier"
    assert "west_lane" in scout.steps[0].decision.plan.active_subtask.target_tags


def test_behavioral_scenarios_cover_failure_modes() -> None:
    blocked = PlannerEvaluationHarness().run_scenario(
        BehavioralScenario(
            name="blocked-route",
            states=[
                build_state(step=50, role="scout", heart=0, frontier_regions=["north_lane"]),
                build_state(
                    step=51,
                    role="scout",
                    heart=0,
                    frontier_regions=["west_lane"],
                    recent_events=[event("path_blocked", 51, "Path was blocked while advancing north.")],
                ),
            ],
        ),
        MemoryStore(),
    )
    empty_deposit = PlannerEvaluationHarness().run_scenario(
        BehavioralScenario(
            name="empty-deposit-target",
            states=[build_state(step=60, role="miner", heart=0, visible_entities=[friendly_hub(), extractor()])],
        ),
        MemoryStore(),
    )

    assert blocked.steps[0].decision.plan.active_subtask.kind == "explore_frontier"
    assert blocked.steps[1].decision.mode == "replan"
    assert "west_lane" in blocked.steps[1].decision.plan.active_subtask.target_tags
    assert empty_deposit.steps[0].decision.plan.active_subtask.kind == "collect_resources"


def test_behavioral_scenarios_reset_planner_state_between_runs() -> None:
    harness = PlannerEvaluationHarness()
    first = harness.run_scenario(
        BehavioralScenario(
            name="first",
            states=[
                build_state(
                    step=10,
                    role="aligner",
                    heart=0,
                    visible_entities=[friendly_hub(), neutral_junction()],
                )
            ],
        ),
        MemoryStore(),
    )
    second = harness.run_scenario(
        BehavioralScenario(
            name="second",
            states=[
                build_state(
                    step=40,
                    role="aligner",
                    heart=0,
                    visible_entities=[friendly_hub(), neutral_junction()],
                )
            ],
        ),
        MemoryStore(),
    )

    assert first.steps[0].decision.mode == "replan"
    assert second.steps[0].decision.mode == "replan"
    assert second.steps[0].decision.plan.agenda_id != first.steps[0].decision.plan.agenda_id


def test_interview_probe_answers_next_action_and_abandon_triggers() -> None:
    store = MemoryStore()
    harness = PlannerEvaluationHarness()
    state = build_state(
        step=70,
        role="aligner",
        heart=0,
        visible_entities=[friendly_hub(), neutral_junction()],
    )

    next_answer = harness.answer_probe(
        InterviewProbeRequest(question_type="what_next", state=state),
        store,
    )
    abandon_answer = harness.answer_probe(
        InterviewProbeRequest(question_type="abandon_triggers", state=state),
        store,
    )

    assert next_answer.subtask_kind == "acquire_heart"
    assert "Acquire a heart" in next_answer.answer
    assert "enemy_seen" in abandon_answer.answer


def test_interview_probe_picks_best_teammate_to_deposit() -> None:
    harness = PlannerEvaluationHarness()
    state = build_state(
        step=80,
        role="aligner",
        heart=0,
        visible_entities=[
            friendly_hub(),
            friendly_agent(entity_id="agent-2", x=1, y=0, role="miner", resources={"oxygen": 5}),
            friendly_agent(entity_id="agent-3", x=4, y=0, role="miner", resources={"oxygen": 2}),
        ],
    )

    answer = harness.answer_probe(
        InterviewProbeRequest(question_type="best_teammate_to_deposit_now", state=state),
        MemoryStore(),
    )

    assert answer.subject_entity_id == "agent-2"
    assert "carrying 5 resources" in answer.answer


def test_interview_probe_breaks_deposit_ties_by_numeric_self_distance() -> None:
    harness = PlannerEvaluationHarness()
    state = build_state(
        step=81,
        role="aligner",
        heart=0,
        position=(9, 1),
        visible_entities=[
            friendly_hub(),
            friendly_agent(entity_id="agent-2", x=10, y=1, role="miner", resources={"oxygen": 5}),
            friendly_agent(entity_id="agent-3", x=0, y=11, role="miner", resources={"oxygen": 5}),
        ],
    )

    answer = harness.answer_probe(
        InterviewProbeRequest(question_type="best_teammate_to_deposit_now", state=state),
        MemoryStore(),
    )

    assert answer.subject_entity_id == "agent-2"
    assert "carrying 5 resources" in answer.answer


def test_interview_probe_ignores_heart_only_teammates_for_deposit() -> None:
    harness = PlannerEvaluationHarness()
    state = build_state(
        step=82,
        role="aligner",
        heart=0,
        visible_entities=[
            friendly_hub(),
            friendly_agent(entity_id="agent-2", x=1, y=0, role="miner", resources={"heart": 1}),
            friendly_agent(entity_id="agent-3", x=2, y=0, role="miner", resources={"oxygen": 2}),
        ],
    )

    answer = harness.answer_probe(
        InterviewProbeRequest(question_type="best_teammate_to_deposit_now", state=state),
        MemoryStore(),
    )

    assert answer.subject_entity_id == "agent-3"
    assert "carrying 2 resources" in answer.answer


def test_interview_probe_explains_why_junction_is_not_a_good_target() -> None:
    store = MemoryStore()
    store.append_belief(
        record_id="belief-east",
        belief_type="east_lane_contested",
        summary="East lane is contested and risky for aligners.",
        game="cogsguard",
        step=89,
        role_context="aligner",
        tags=["junction", "east_lane", "aligner"],
        importance=0.9,
        confidence=0.7,
    )
    harness = PlannerEvaluationHarness()
    state = build_state(
        step=90,
        role="aligner",
        heart=0,
        visible_entities=[friendly_hub(), neutral_junction(labels=["junction", "neutral", "east_lane"])],
    )

    answer = harness.answer_probe(
        InterviewProbeRequest(question_type="why_not_target", state=state, target_entity_id="junction@1,0"),
        store,
    )

    assert "missing_heart" in answer.answer
    assert "East lane is contested and risky for aligners." in answer.answer
    assert "belief-east" in answer.evidence_ids


def test_scenario_result_exposes_latest_plan_markdown() -> None:
    result = ScenarioResult(
        name="aligner-heart-capture",
        steps=[
            ScenarioStepResult(
                step_index=0,
                state_step=10,
                decision=PlannerDecision(
                    mode="replan",
                    plan=AgendaPlan(
                        agenda_id="agenda-1",
                        summary="Capture east junction",
                        active_subtask=SubtaskPlan(
                            subtask_id="subtask-1",
                            kind="capture_neutral_junction",
                            summary="Take the east neutral junction",
                        ),
                    ),
                ),
            )
        ],
    )

    markdown = result.latest_plan_markdown()

    assert "# Plan: Capture east junction" in markdown
    assert "- kind: capture_neutral_junction" in markdown


def test_resource_total_ignores_integer_metadata_fields() -> None:
    entity = SemanticEntity(
        entity_id="agent-2",
        entity_type="agent",
        position=GridPosition(x=1, y=0),
        labels=["friendly"],
        attributes={
            "team": "cogs",
            "role": "miner",
            "agent_id": 2,
            "global_x": 101,
            "global_y": 202,
            "heart": 1,
            "oxygen": 3,
        },
    )

    assert resource_total(entity) == 3
