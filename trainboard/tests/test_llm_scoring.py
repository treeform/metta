from pathlib import Path

from metta.trainingboard.llm_scoring import (
    LLM_RUBRIC_VERSION,
    LLMScoringSummary,
    load_llm_score_cache,
    score_tasks_with_openai,
    write_llm_score_cache,
)
from metta.trainingboard.models import LLMTaskScoreCacheEntry, LLMTaskScores


def test_score_tasks_with_openai_reuses_cache(monkeypatch, tmp_path: Path, make_llm_scores, make_paper) -> None:
    cache_path = tmp_path / "llm_cache.ndjson"
    model = "gpt-4.1-mini"
    cached = LLMTaskScoreCacheEntry(
        gid="task-1",
        modified_at="2026-03-04T00:00:00Z",
        model=model,
        rubric_version=LLM_RUBRIC_VERSION,
        scored_at="2026-03-04T01:00:00+00:00",
        scores=make_llm_scores(rationale="cached"),
    )
    write_llm_score_cache(cache_path, {"task-1": cached})

    def fail_if_called(*args, **kwargs) -> LLMTaskScores:  # noqa: ARG001
        raise AssertionError("LLM should not be called when cache entry is valid.")

    monkeypatch.setattr("metta.trainingboard.llm_scoring._score_task_with_openai", fail_if_called)
    scores, summary = score_tasks_with_openai(
        [make_paper("task-1", modified_at="2026-03-04T00:00:00Z")],
        model=model,
        api_key="key-1",
        cache_path=cache_path,
        task_limit=1,
        force_refresh=False,
    )

    assert "task-1" in scores
    assert isinstance(summary, LLMScoringSummary)
    assert summary.reused_count == 1
    assert summary.scored_count == 0
    assert summary.task_offset == 0
    assert summary.task_limit == 1


def test_score_tasks_with_openai_writes_new_scores(monkeypatch, tmp_path: Path, make_llm_scores, make_paper) -> None:
    cache_path = tmp_path / "llm_cache.ndjson"

    def fake_score(*args, **kwargs) -> LLMTaskScores:  # noqa: ARG001
        return make_llm_scores(rationale="cached")

    monkeypatch.setattr("metta.trainingboard.llm_scoring._score_task_with_openai", fake_score)
    scores, summary = score_tasks_with_openai(
        [make_paper("task-1"), make_paper("task-2")],
        model="gpt-4.1-mini",
        api_key="key-1",
        cache_path=cache_path,
        task_limit=1,
        force_refresh=False,
    )

    assert list(scores.keys()) == ["task-1"]
    assert summary.processed_count == 1
    assert summary.scored_count == 1
    assert summary.task_offset == 0
    assert summary.task_limit == 1
    reloaded_cache = load_llm_score_cache(cache_path)
    assert "task-1" in reloaded_cache


def test_score_tasks_with_openai_respects_offset(monkeypatch, tmp_path: Path, make_llm_scores, make_paper) -> None:
    cache_path = tmp_path / "llm_cache.ndjson"

    def fake_score(*args, **kwargs) -> LLMTaskScores:  # noqa: ARG001
        return make_llm_scores(rationale="cached")

    monkeypatch.setattr("metta.trainingboard.llm_scoring._score_task_with_openai", fake_score)
    scores, summary = score_tasks_with_openai(
        [make_paper("task-1"), make_paper("task-2"), make_paper("task-3")],
        model="gpt-4.1-mini",
        api_key="key-1",
        cache_path=cache_path,
        task_limit=1,
        task_offset=1,
        force_refresh=False,
    )

    assert list(scores.keys()) == ["task-2"]
    assert summary.task_offset == 1
    assert summary.task_limit == 1
    assert summary.processed_count == 1
