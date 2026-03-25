from datetime import UTC, datetime

from metta.trainingboard.models import LLMTaskScores, ResearchPaperRecord, TaskExecutionScores
from metta.trainingboard.pipeline_metrics import WandbRunSample

DEFAULT_AXIS_SCORES = {
    "experience_parallelism": 0.5,
    "experience_quality": 0.4,
    "loss_parallelism": 0.3,
    "loss_signal_quality": 0.2,
    "parameter_parallelism": 0.1,
    "hyperparameter_quality": 0.05,
}

DEFAULT_EXECUTION_SCORES = {
    "simplicity": 0.6,
    "time_to_implement": 0.65,
    "failure_likelihood": 0.2,
    "dependency_load": 0.25,
    "measurement_speed": 0.7,
    "reversibility": 0.75,
}


def make_paper(
    gid: str = "task-1",
    *,
    title: str | None = None,
    notes: str = "",
    modified_at: str = "",
    permalink_url: str | None = None,
    custom_fields: dict[str, str] | None = None,
    paper_links: list[str] | None = None,
    recommendations: list[str] | None = None,
    inferred_axis_scores: dict[str, float] | None = None,
) -> ResearchPaperRecord:
    return ResearchPaperRecord(
        gid=gid,
        title=title or f"Task {gid}",
        notes=notes,
        permalink_url=permalink_url or f"https://example.com/{gid}",
        created_at="",
        modified_at=modified_at,
        custom_fields=custom_fields or {},
        paper_links=paper_links or [],
        recommendations=recommendations or [],
        inferred_axis_scores=inferred_axis_scores or {},
    )


def make_execution_scores(**overrides: float) -> TaskExecutionScores:
    return TaskExecutionScores(**(DEFAULT_EXECUTION_SCORES | overrides))


def make_llm_scores(
    *,
    axis_scores: dict[str, float] | None = None,
    execution_scores: TaskExecutionScores | None = None,
    evidence_confidence: float = 0.8,
    rationale: str = "",
) -> LLMTaskScores:
    return LLMTaskScores(
        axis_scores=DEFAULT_AXIS_SCORES | (axis_scores or {}),
        execution_scores=execution_scores or make_execution_scores(),
        evidence_confidence=evidence_confidence,
        rationale=rationale,
    )


def make_run_sample(
    run_id: str = "run-1",
    *,
    display_name: str | None = None,
    state: str = "finished",
    created_at: datetime | None = None,
    summary_metrics: dict[str, float] | None = None,
) -> WandbRunSample:
    return WandbRunSample(
        run_id=run_id,
        display_name=display_name or run_id,
        state=state,
        created_at=created_at or datetime(2026, 3, 5, tzinfo=UTC),
        summary_metrics=summary_metrics or {},
        tags=[],
    )
