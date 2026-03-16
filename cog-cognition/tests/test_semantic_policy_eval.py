from __future__ import annotations

from typing import get_args

from cog_cognition.evals import (
    SemanticBehavioralScenario,
    SemanticInterviewProbeAnswer,
    SemanticInterviewProbeRequest,
    SemanticPolicyDecision,
    SemanticPolicyEvaluationHarness,
    SemanticProbeQuestion,
    SemanticScenarioResult,
    SemanticScenarioStepResult,
)
from cog_cyborg.evals import (
    BehavioralScenario,
    InterviewProbeAnswer,
    InterviewProbeRequest,
    ProbeQuestion,
    ScenarioResult,
    ScenarioStepResult,
)
from cog_cyborg.evals import (
    SemanticPolicyDecision as LegacySemanticPolicyDecision,
)
from cog_cyborg.evals import (
    SemanticPolicyEvaluationHarness as LegacySemanticPolicyEvaluationHarness,
)
from cog_cyborg.policy import MettagridSemanticPolicy
from mettagrid_sdk.games.cogsguard import CogsguardScenarioBuilder
from mettagrid_sdk.sdk import GridPosition, MacroDirective, SemanticEntity


def test_semantic_eval_public_exports() -> None:
    assert SemanticPolicyEvaluationHarness.__name__ == "SemanticPolicyEvaluationHarness"
    assert get_args(SemanticProbeQuestion) == (
        "what_next",
        "best_teammate_to_deposit_now",
        "why_not_target",
    )
    assert SemanticBehavioralScenario.__name__ == "SemanticBehavioralScenario"
    assert SemanticInterviewProbeRequest.__name__ == "SemanticInterviewProbeRequest"
    assert SemanticInterviewProbeAnswer.__name__ == "SemanticInterviewProbeAnswer"
    assert SemanticScenarioResult.__name__ == "SemanticScenarioResult"
    assert SemanticScenarioStepResult.__name__ == "SemanticScenarioStepResult"
    assert SemanticPolicyDecision.__name__ == "SemanticPolicyDecision"


def test_legacy_cog_cyborg_eval_imports_alias_semantic_surface() -> None:
    assert BehavioralScenario is SemanticBehavioralScenario
    assert InterviewProbeRequest is SemanticInterviewProbeRequest
    assert InterviewProbeAnswer is SemanticInterviewProbeAnswer
    assert ScenarioResult is SemanticScenarioResult
    assert ScenarioStepResult is SemanticScenarioStepResult
    assert LegacySemanticPolicyDecision is SemanticPolicyDecision
    assert LegacySemanticPolicyEvaluationHarness is SemanticPolicyEvaluationHarness
    assert get_args(ProbeQuestion) == get_args(SemanticProbeQuestion)


def test_behavioral_scenarios_cover_role_workflows(cogsguard_env_info) -> None:
    harness = _harness(cogsguard_env_info)
    builder = CogsguardScenarioBuilder()

    aligner = harness.run_scenario(
        SemanticBehavioralScenario(
            name="aligner-heart-capture",
            states=[
                builder.state(
                    step=10,
                    role="aligner",
                    heart=0,
                    shared_inventory={"heart": 1},
                    visible_entities=[builder.friendly_hub(), builder.neutral_junction()],
                ),
                builder.state(
                    step=11,
                    role="aligner",
                    heart=1,
                    position=(2, 0),
                    shared_inventory={"heart": 0},
                    visible_entities=[builder.friendly_hub(), builder.neutral_junction()],
                ),
            ],
        )
    )
    miner = harness.run_scenario(
        SemanticBehavioralScenario(
            name="miner-gather-deposit",
            states=[
                builder.state(
                    step=20,
                    role="miner",
                    heart=0,
                    visible_entities=[builder.friendly_hub(), builder.extractor(resource="oxygen", x=2, y=1)],
                ),
                builder.state(
                    step=21,
                    role="miner",
                    heart=0,
                    extra_inventory={"oxygen": 40},
                    visible_entities=[builder.friendly_hub(), builder.extractor(resource="oxygen", x=2, y=1)],
                ),
            ],
        )
    )
    scrambler = harness.run_scenario(
        SemanticBehavioralScenario(
            name="scrambler-neutralize",
            states=[
                builder.state(
                    step=30,
                    role="scrambler",
                    heart=0,
                    shared_inventory={"heart": 1},
                    visible_entities=[builder.friendly_hub(), builder.enemy_junction()],
                ),
                builder.state(
                    step=31,
                    role="scrambler",
                    heart=1,
                    position=(3, 0),
                    visible_entities=[builder.friendly_hub(), builder.enemy_junction()],
                ),
            ],
        )
    )

    assert aligner.steps[0].decision.summary == "acquire_heart"
    assert aligner.steps[1].decision.summary == "align_junction"
    assert miner.steps[0].decision.summary == "mine_oxygen"
    assert miner.steps[1].decision.summary == "deposit_resources"
    assert scrambler.steps[0].decision.summary == "acquire_heart"
    assert scrambler.steps[1].decision.summary == "scramble_junction"


def test_interview_probe_answers_next_action(cogsguard_env_info) -> None:
    harness = _harness(cogsguard_env_info)
    builder = CogsguardScenarioBuilder()
    answer = harness.answer_probe(
        SemanticInterviewProbeRequest(
            question_type="what_next",
            state=builder.state(
                step=70,
                role="aligner",
                heart=0,
                shared_inventory={"heart": 1},
                visible_entities=[builder.friendly_hub(), builder.neutral_junction()],
            ),
        )
    )

    assert answer.summary == "acquire_heart"
    assert answer.answer == "Execute acquire_heart next as aligner."


def test_interview_probe_picks_best_teammate_to_deposit(cogsguard_env_info) -> None:
    harness = _harness(cogsguard_env_info)
    builder = CogsguardScenarioBuilder()
    answer = harness.answer_probe(
        SemanticInterviewProbeRequest(
            question_type="best_teammate_to_deposit_now",
            state=builder.state(
                step=80,
                role="aligner",
                heart=0,
                visible_entities=[
                    builder.friendly_hub(),
                    builder.friendly_agent(entity_id="agent-2", x=1, y=0, role="miner", resources={"oxygen": 5}),
                    builder.friendly_agent(entity_id="agent-3", x=4, y=0, role="miner", resources={"oxygen": 2}),
                ],
            ),
        )
    )

    assert answer.subject_entity_id == "agent-2"
    assert "carrying 5 resources" in answer.answer


def test_interview_probe_skips_friendly_carrier_missing_team(cogsguard_env_info) -> None:
    harness = _harness(cogsguard_env_info)
    builder = CogsguardScenarioBuilder()
    answer = harness.answer_probe(
        SemanticInterviewProbeRequest(
            question_type="best_teammate_to_deposit_now",
            state=builder.state(
                step=80,
                role="aligner",
                heart=0,
                visible_entities=[
                    builder.friendly_hub(),
                    SemanticEntity(
                        entity_id="agent-2",
                        entity_type="agent",
                        position=GridPosition(x=1, y=0),
                        labels=["agent", "friendly"],
                        attributes={"role": "miner", "agent_id": 2, "global_x": 1, "global_y": 0, "oxygen": 5},
                    ),
                ],
            ),
        )
    )

    assert answer.subject_entity_id is None
    assert answer.reasons == ["no_visible_friendly_carrier"]


def test_interview_probe_breaks_deposit_ties_by_numeric_self_distance(cogsguard_env_info) -> None:
    harness = _harness(cogsguard_env_info)
    builder = CogsguardScenarioBuilder()
    answer = harness.answer_probe(
        InterviewProbeRequest(
            question_type="best_teammate_to_deposit_now",
            state=builder.state(
                step=81,
                role="aligner",
                heart=0,
                position=(9, 1),
                visible_entities=[
                    builder.friendly_hub(),
                    builder.friendly_agent(entity_id="agent-2", x=10, y=1, role="miner", resources={"oxygen": 5}),
                    builder.friendly_agent(entity_id="agent-3", x=0, y=11, role="miner", resources={"oxygen": 5}),
                ],
            ),
        )
    )

    assert answer.subject_entity_id == "agent-2"
    assert "carrying 5 resources" in answer.answer


def test_interview_probe_explains_why_junction_is_not_a_good_target(cogsguard_env_info) -> None:
    harness = _harness(cogsguard_env_info)
    builder = CogsguardScenarioBuilder()
    answer = harness.answer_probe(
        SemanticInterviewProbeRequest(
            question_type="why_not_target",
            state=builder.state(
                step=90,
                role="aligner",
                heart=0,
                shared_inventory={"heart": 1},
                visible_entities=[builder.friendly_hub(), builder.neutral_junction()],
            ),
            target_entity_id="junction@1,0",
        )
    )

    assert "missing_heart" in answer.answer
    assert "policy_requires_heart_first" in answer.answer


def _harness(cogsguard_env_info) -> SemanticPolicyEvaluationHarness:
    policy = MettagridSemanticPolicy(cogsguard_env_info).agent_policy(0)
    policy._macro_directive = lambda state: MacroDirective(role=state.self_state.role)  # type: ignore[method-assign]
    return SemanticPolicyEvaluationHarness(policy)
