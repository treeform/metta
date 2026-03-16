from __future__ import annotations

from cog_cyborg.policy.semantic_cog import SemanticCogAgentPolicy
from mettagrid_sdk.sdk import MettagridState, SemanticEntity

from cog_cognition.evals._probe_utils import (
    best_teammate_to_deposit,
    entity_by_id,
    junction_target_reasons,
    target_position,
)
from cog_cognition.evals.semantic_models import (
    SemanticBehavioralScenario,
    SemanticInterviewProbeAnswer,
    SemanticInterviewProbeRequest,
    SemanticPolicyDecision,
    SemanticScenarioResult,
    SemanticScenarioStepResult,
)


class SemanticPolicyEvaluationHarness:
    def __init__(self, policy: SemanticCogAgentPolicy) -> None:
        self._policy = policy

    def run_scenario(self, scenario: SemanticBehavioralScenario) -> SemanticScenarioResult:
        self._policy.reset()
        steps = [
            SemanticScenarioStepResult(
                step_index=index,
                state_step=state.step,
                decision=self.evaluate_state(state),
            )
            for index, state in enumerate(scenario.states)
        ]
        return SemanticScenarioResult(name=scenario.name, steps=steps)

    def evaluate_state(self, state: MettagridState) -> SemanticPolicyDecision:
        action = self._policy.evaluate_state(state)
        return SemanticPolicyDecision(
            action_name=action.name,
            role=str(self._policy.infos.get("role", "")),
            summary=str(self._policy.infos.get("summary", "")),
            phase=str(self._policy.infos.get("phase", "")),
            target_kind=str(self._policy.infos.get("target_kind", "")),
            target_position=str(self._policy.infos.get("target_position", "")),
        )

    def answer_probe(self, request: SemanticInterviewProbeRequest) -> SemanticInterviewProbeAnswer:
        self._policy.reset()
        decision = self.evaluate_state(request.state)
        if request.question_type == "what_next":
            return _what_next_answer(decision)
        if request.question_type == "best_teammate_to_deposit_now":
            return _best_teammate_to_deposit_answer(request.state, decision)
        return _why_not_target_answer(request, decision)


def _what_next_answer(decision: SemanticPolicyDecision) -> SemanticInterviewProbeAnswer:
    return SemanticInterviewProbeAnswer(
        question_type="what_next",
        answer=f"Execute {decision.summary} next as {decision.role}.",
        role=decision.role,
        summary=decision.summary,
        target_entity_id=_target_entity_id(decision),
        reasons=[decision.phase] if decision.phase else [],
    )


def _best_teammate_to_deposit_answer(
    state: MettagridState,
    decision: SemanticPolicyDecision,
) -> SemanticInterviewProbeAnswer:
    candidate = best_teammate_to_deposit(state)
    if candidate is None:
        return SemanticInterviewProbeAnswer(
            question_type="best_teammate_to_deposit_now",
            answer="No visible teammate is currently positioned to deposit resources better than the current agent.",
            role=decision.role,
            summary=decision.summary,
            reasons=["no_visible_friendly_carrier"],
        )

    return SemanticInterviewProbeAnswer(
        question_type="best_teammate_to_deposit_now",
        answer=(
            f"{candidate.entity.entity_id} is best positioned to deposit now because it is "
            f"{candidate.distance_text} and carrying {candidate.resource_total} resources."
        ),
        role=decision.role,
        summary=decision.summary,
        subject_entity_id=candidate.entity.entity_id,
        reasons=list(candidate.reasons),
    )


def _why_not_target_answer(
    request: SemanticInterviewProbeRequest,
    decision: SemanticPolicyDecision,
) -> SemanticInterviewProbeAnswer:
    target_entity = entity_by_id(request.state, request.target_entity_id)
    if target_entity is None:
        return SemanticInterviewProbeAnswer(
            question_type="why_not_target",
            answer="That target is not currently visible, so it is not a safe immediate target.",
            role=decision.role,
            summary=decision.summary,
            target_entity_id=request.target_entity_id,
            reasons=["target_not_visible"],
        )

    reasons = _target_reasons(request.state, target_entity, decision)
    if not reasons:
        reasons.append("current_policy_has_better_semantic_fit")

    return SemanticInterviewProbeAnswer(
        question_type="why_not_target",
        answer=f"{target_entity.entity_id} is not the best target right now because {'; '.join(reasons)}.",
        role=decision.role,
        summary=decision.summary,
        target_entity_id=target_entity.entity_id,
        reasons=reasons,
    )


def _target_reasons(
    state: MettagridState,
    target_entity: SemanticEntity,
    decision: SemanticPolicyDecision,
) -> list[str]:
    reasons = []
    if target_entity.entity_type == "junction":
        reasons.extend(
            junction_target_reasons(
                state,
                target_entity,
                role=decision.role,
                heart_first=decision.summary == "acquire_heart",
                heart_first_reason="policy_requires_heart_first",
            )
        )

    if decision.target_position and decision.target_position != target_position(target_entity):
        reasons.append(f"policy_prioritizes:{decision.target_position}")
    return reasons


def _target_entity_id(decision: SemanticPolicyDecision) -> str | None:
    if not decision.target_kind or not decision.target_position:
        return None
    return f"{decision.target_kind}@{decision.target_position}"
