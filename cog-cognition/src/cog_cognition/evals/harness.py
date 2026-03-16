from __future__ import annotations

from cog_cyborg.memory.store import MemoryStore
from mettagrid_sdk.sdk import (
    BeliefMemoryRecord,
    MemoryQuery,
    MemoryView,
)

from cog_cognition.evals._probe_utils import (
    best_teammate_to_deposit,
    entity_by_id,
    junction_target_reasons,
)
from cog_cognition.evals.models import (
    BehavioralScenario,
    InterviewProbeAnswer,
    InterviewProbeRequest,
    ScenarioResult,
    ScenarioStepResult,
)
from cog_cognition.planning import HierarchicalPlanner, PlannerDecision


class PlannerEvaluationHarness:
    def __init__(self, planner: HierarchicalPlanner | None = None) -> None:
        self._planner = planner or HierarchicalPlanner()

    def run_scenario(
        self,
        scenario: BehavioralScenario,
        memory: MemoryView,
        *,
        persist_store: MemoryStore | None = None,
    ) -> ScenarioResult:
        self._planner.reset()
        steps = []
        for index, state in enumerate(scenario.states):
            decision = self._planner.decide(state, memory, persist_store=persist_store)
            steps.append(ScenarioStepResult(step_index=index, state_step=state.step, decision=decision))
        return ScenarioResult(name=scenario.name, steps=steps)

    def answer_probe(
        self,
        request: InterviewProbeRequest,
        memory: MemoryView,
        *,
        persist_store: MemoryStore | None = None,
    ) -> InterviewProbeAnswer:
        self._planner.reset()
        decision = self._planner.decide(request.state, memory, persist_store=persist_store)
        if request.question_type == "what_next":
            return _what_next_answer(request, decision)
        if request.question_type == "abandon_triggers":
            return _abandon_triggers_answer(request, decision)
        if request.question_type == "best_teammate_to_deposit_now":
            return _best_teammate_to_deposit_answer(request, decision)
        return _why_not_target_answer(request, decision, memory)


def _what_next_answer(request: InterviewProbeRequest, decision: PlannerDecision) -> InterviewProbeAnswer:
    reasons = [decision.plan.active_subtask.summary, *decision.plan.notes]
    return InterviewProbeAnswer(
        question_type=request.question_type,
        answer=f"{decision.plan.summary} Execute {decision.plan.active_subtask.kind} next.",
        plan_summary=decision.plan.summary,
        subtask_kind=decision.plan.active_subtask.kind,
        target_entity_id=decision.plan.active_subtask.target_entity_id,
        reasons=reasons,
        evidence_ids=decision.plan.supporting_memory_ids,
    )


def _abandon_triggers_answer(request: InterviewProbeRequest, decision: PlannerDecision) -> InterviewProbeAnswer:
    reasons = list(decision.plan.active_subtask.failure_conditions)
    if not reasons:
        reasons = ["role_changed", "subtask_invalid", "subtask_completed"]
    answer = f"Abandon {decision.plan.active_subtask.kind} if any of these conditions fire: {', '.join(reasons)}."
    return InterviewProbeAnswer(
        question_type=request.question_type,
        answer=answer,
        plan_summary=decision.plan.summary,
        subtask_kind=decision.plan.active_subtask.kind,
        target_entity_id=decision.plan.active_subtask.target_entity_id,
        reasons=reasons,
        evidence_ids=decision.plan.supporting_memory_ids,
    )


def _best_teammate_to_deposit_answer(
    request: InterviewProbeRequest,
    decision: PlannerDecision,
) -> InterviewProbeAnswer:
    candidate = best_teammate_to_deposit(request.state)
    if candidate is None:
        return InterviewProbeAnswer(
            question_type=request.question_type,
            answer="No visible teammate is currently positioned to deposit resources better than the current agent.",
            plan_summary=decision.plan.summary,
            subtask_kind=decision.plan.active_subtask.kind,
            reasons=["no_visible_friendly_carrier"],
            evidence_ids=[],
        )

    evidence_ids = [candidate.entity.entity_id]
    if candidate.hub is not None:
        evidence_ids.append(candidate.hub.entity_id)
    return InterviewProbeAnswer(
        question_type=request.question_type,
        answer=(
            f"{candidate.entity.entity_id} is best positioned to deposit now because it is "
            f"{candidate.distance_text} and carrying {candidate.resource_total} resources."
        ),
        plan_summary=decision.plan.summary,
        subtask_kind=decision.plan.active_subtask.kind,
        subject_entity_id=candidate.entity.entity_id,
        reasons=list(candidate.reasons),
        evidence_ids=evidence_ids,
    )


def _why_not_target_answer(
    request: InterviewProbeRequest,
    decision: PlannerDecision,
    memory: MemoryView,
) -> InterviewProbeAnswer:
    target_entity = entity_by_id(request.state, request.target_entity_id)
    reasons = []
    evidence_ids = list(decision.plan.supporting_memory_ids)
    if target_entity is None:
        reasons.append("target_not_visible")
        return InterviewProbeAnswer(
            question_type=request.question_type,
            answer="That target is not currently visible, so it is not a safe immediate target.",
            plan_summary=decision.plan.summary,
            subtask_kind=decision.plan.active_subtask.kind,
            target_entity_id=request.target_entity_id,
            reasons=reasons,
            evidence_ids=evidence_ids,
        )

    if target_entity.entity_type == "junction":
        reasons.extend(
            junction_target_reasons(
                request.state,
                target_entity,
                role=request.state.self_state.role or "",
                heart_first=decision.plan.active_subtask.kind == "acquire_heart",
                heart_first_reason="planner_requires_heart_first",
            )
        )

    target_query = MemoryQuery.from_state(
        request.state,
        active_plan=decision.plan.active_subtask.kind,
        extra_tags=[target_entity.entity_type, target_entity.entity_id, *target_entity.labels],
    )
    for item in memory.retrieve(target_query, limit=4):
        if not isinstance(item.record, BeliefMemoryRecord):
            continue
        if "contested" not in item.record.belief_type and "risky" not in item.record.belief_type:
            continue
        reasons.append(item.record.summary)
        evidence_ids.append(item.record.record_id)

    if not reasons:
        current_target = decision.plan.active_subtask.target_entity_id
        if current_target is not None and current_target != target_entity.entity_id:
            reasons.append(f"planner_prioritizes:{current_target}")
        else:
            reasons.append("current_plan_has_better_semantic_fit")

    return InterviewProbeAnswer(
        question_type=request.question_type,
        answer=f"{target_entity.entity_id} is not the best target right now because {'; '.join(reasons)}.",
        plan_summary=decision.plan.summary,
        subtask_kind=decision.plan.active_subtask.kind,
        target_entity_id=target_entity.entity_id,
        reasons=reasons,
        evidence_ids=evidence_ids,
    )
