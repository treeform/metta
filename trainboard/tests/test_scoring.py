import metta.trainingboard.scoring as scoring_module
from metta.trainingboard.models import (
    AxisPanel,
    DashboardSnapshot,
    RankedTask,
    TaskRankingSnapshot,
    TrainingPipelineSnapshot,
)
from metta.trainingboard.scoring import (
    build_dashboard_snapshot,
    build_dashboard_snapshot_from_cache,
    build_task_leaderboards,
    build_task_ranking_snapshot,
    build_task_ranking_snapshot_from_cache,
)


def _panel(snapshot: DashboardSnapshot, axis_id: str) -> AxisPanel:
    return next(panel for panel in snapshot.ranked_axes if panel.axis_id == axis_id)


def _ranked_task(snapshot: TaskRankingSnapshot, gid: str) -> RankedTask:
    return next(task for task in snapshot.ranked_tasks if task.gid == gid)


def test_dashboard_snapshot_contains_six_axes() -> None:
    snapshot = build_dashboard_snapshot([])
    assert len(snapshot.ranked_axes) == 6
    assert {panel.axis_id for panel in snapshot.ranked_axes} == {
        "experience_parallelism",
        "experience_quality",
        "loss_parallelism",
        "loss_signal_quality",
        "parameter_parallelism",
        "hyperparameter_quality",
    }


def test_experience_parallelism_multiplier_increases_with_relevant_evidence(make_paper) -> None:
    baseline = build_dashboard_snapshot([])
    boosted = build_dashboard_snapshot(
        [
            make_paper(
                "paper-1",
                title="Scaling GPU actor rollout throughput",
                notes="We improved rollout actors and simulation parallelism using more GPUs.",
                paper_links=["https://arxiv.org/abs/1234.5678"],
                recommendations=["Recommendation: increase actor throughput across idle GPUs."],
                inferred_axis_scores={"experience_parallelism": 0.72},
            )
        ]
    )

    baseline_panel = _panel(baseline, "experience_parallelism")
    boosted_panel = _panel(boosted, "experience_parallelism")

    assert boosted_panel.evidence_count == 1
    assert boosted_panel.opportunity_score > baseline_panel.opportunity_score


def test_snapshot_compatibility_helpers_remain_available() -> None:
    dashboard = DashboardSnapshot.build(ranked_axes=[])
    ranking = TaskRankingSnapshot.build(
        tasks_scored=0,
        impact_metrics=[],
        execution_metrics=[],
        ranked_tasks=[],
    )
    unavailable = TrainingPipelineSnapshot.unavailable(source="wandb_state_samples", note="unavailable")

    assert dashboard.generated_at
    assert ranking.generated_at
    assert unavailable.available is False
    assert unavailable.notes == ["unavailable"]


def test_ranked_axes_keep_fixed_axis_order() -> None:
    snapshot = build_dashboard_snapshot([])
    indices = [panel.index for panel in snapshot.ranked_axes]
    assert indices == [1, 2, 3, 4, 5, 6]


def test_short_keyword_matches_token_boundary_only(make_paper) -> None:
    snapshot = build_dashboard_snapshot(
        [
            make_paper(
                "paper-stddev",
                title="Rollout variance monitoring",
                notes="This report focuses on stddev drift and normalization only.",
            )
        ]
    )

    loss_signal_panel = _panel(snapshot, "loss_signal_quality")
    assert loss_signal_panel.evidence_count == 0


def test_dashboard_snapshot_uses_llm_axis_scores_without_heuristic_fallback(make_llm_scores, make_paper) -> None:
    llm_scores = make_llm_scores(
        axis_scores={
            "experience_parallelism": 0.91,
            "experience_quality": 0.0,
            "loss_parallelism": 0.0,
            "loss_signal_quality": 0.0,
            "parameter_parallelism": 0.0,
            "hyperparameter_quality": 0.0,
        },
    )
    papers = [
        make_paper(
            "task-llm-only",
            title="Opaque proposal",
        ),
        make_paper(
            "task-fallback",
            title="Fallback actor throughput candidate",
            inferred_axis_scores={"experience_parallelism": 0.62},
        ),
    ]
    heuristic_snapshot = build_dashboard_snapshot(papers)
    llm_snapshot = build_dashboard_snapshot(papers, llm_scores_by_gid={"task-llm-only": llm_scores})

    heuristic_panel = _panel(heuristic_snapshot, "experience_parallelism")
    llm_panel = _panel(llm_snapshot, "experience_parallelism")
    assert heuristic_panel.evidence_count == 1
    assert llm_panel.evidence_count == 1
    assert "Opaque proposal" in llm_panel.evidence_titles
    assert "Fallback actor throughput candidate" not in llm_panel.evidence_titles


def test_task_ranking_contains_twelve_metrics(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-1",
                title="Increase rollout actor throughput with better GPU parallelism",
                notes="Small bug fix plus logging for actor throughput benchmark.",
                custom_fields={"Complexity": "Low"},
                paper_links=["https://arxiv.org/abs/1234.5678"],
                recommendations=["Use a quick instrumentation pass to validate wall-clock gain."],
                inferred_axis_scores={"experience_parallelism": 0.68},
            )
        ],
        limit=5,
    )

    ranked_task = snapshot.ranked_tasks[0]
    assert snapshot.tasks_scored == 1
    assert len(snapshot.impact_metrics) == 6
    assert len(snapshot.execution_metrics) == 6
    assert set(ranked_task.axis_scores.keys()) == {
        "experience_parallelism",
        "experience_quality",
        "loss_parallelism",
        "loss_signal_quality",
        "parameter_parallelism",
        "hyperparameter_quality",
    }
    assert set(ranked_task.execution_scores.model_dump().keys()) == {
        "simplicity",
        "time_to_implement",
        "failure_likelihood",
        "dependency_load",
        "measurement_speed",
        "reversibility",
    }
    assert all(0.0 <= value <= 1.0 for value in ranked_task.axis_scores.values())
    assert all(0.0 <= value <= 1.0 for value in ranked_task.execution_scores.model_dump().values())


def test_task_ranking_prefers_high_feasibility_when_impact_is_similar(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-feasible",
                title="GPU actor throughput logging fix",
                notes="Quick bug fix with incremental config change and direct benchmark metric.",
                custom_fields={"Complexity": "Low"},
                inferred_axis_scores={"experience_parallelism": 0.65},
            ),
            make_paper(
                "task-risky",
                title="Distributed GPU actor rewrite",
                notes="Novel from-scratch distributed architecture migration with API integration.",
                custom_fields={"Complexity": "High"},
                inferred_axis_scores={"experience_parallelism": 0.66},
            ),
        ],
        limit=5,
    )

    feasible_task = _ranked_task(snapshot, "task-feasible")
    risky_task = _ranked_task(snapshot, "task-risky")
    assert feasible_task.feasibility_score > risky_task.feasibility_score
    assert feasible_task.execution_scores.failure_likelihood < risky_task.execution_scores.failure_likelihood
    assert snapshot.ranked_tasks[0].gid == "task-feasible"


def test_task_ranking_complexity_buckets_stay_ordered(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-low",
                title="Actor throughput low bucket",
                notes="Incremental actor throughput work with clear measurement.",
                custom_fields={"Complexity": "Low"},
                inferred_axis_scores={"experience_parallelism": 0.65},
            ),
            make_paper(
                "task-medium",
                title="Actor throughput medium bucket",
                notes="Incremental actor throughput work with clear measurement.",
                custom_fields={"Complexity": "Moderate"},
                inferred_axis_scores={"experience_parallelism": 0.65},
            ),
            make_paper(
                "task-high",
                title="Actor throughput high bucket",
                notes="Incremental actor throughput work with clear measurement.",
                custom_fields={"Complexity": "High"},
                inferred_axis_scores={"experience_parallelism": 0.65},
            ),
        ],
        limit=5,
    )

    low_complexity = _ranked_task(snapshot, "task-low")
    medium_complexity = _ranked_task(snapshot, "task-medium")
    high_complexity = _ranked_task(snapshot, "task-high")

    assert low_complexity.execution_scores.simplicity > medium_complexity.execution_scores.simplicity
    assert medium_complexity.execution_scores.simplicity > high_complexity.execution_scores.simplicity
    assert low_complexity.execution_scores.time_to_implement > medium_complexity.execution_scores.time_to_implement
    assert medium_complexity.execution_scores.time_to_implement > high_complexity.execution_scores.time_to_implement
    assert low_complexity.execution_scores.failure_likelihood < medium_complexity.execution_scores.failure_likelihood
    assert medium_complexity.execution_scores.failure_likelihood < high_complexity.execution_scores.failure_likelihood


def test_task_ranking_limit_applies(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [make_paper(f"task-{index}") for index in range(3)],
        limit=2,
    )
    assert snapshot.tasks_scored == 3
    assert len(snapshot.ranked_tasks) == 2


def test_task_ranking_uses_llm_scores_when_provided(
    make_execution_scores,
    make_llm_scores,
    make_paper,
) -> None:
    llm_scores = make_llm_scores(
        axis_scores={
            "experience_parallelism": 0.91,
            "experience_quality": 0.12,
            "loss_parallelism": 0.18,
            "loss_signal_quality": 0.22,
            "parameter_parallelism": 0.35,
            "hyperparameter_quality": 0.14,
        },
        execution_scores=make_execution_scores(
            simplicity=0.8,
            time_to_implement=0.78,
            failure_likelihood=0.2,
            dependency_load=0.15,
            measurement_speed=0.73,
            reversibility=0.76,
        ),
        evidence_confidence=0.87,
        rationale="Focused GPU throughput proposal with clear validation path.",
    )
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-llm",
                title="Placeholder",
            )
        ],
        limit=5,
        llm_scores_by_gid={"task-llm": llm_scores},
    )

    ranked_task = snapshot.ranked_tasks[0]
    assert ranked_task.axis_scores["experience_parallelism"] == 0.91
    assert ranked_task.execution_scores.simplicity == 0.8
    assert ranked_task.evidence_confidence == 0.87


def test_task_ranking_can_require_llm_scores(make_execution_scores, make_llm_scores, make_paper) -> None:
    llm_scores = make_llm_scores(
        axis_scores={
            "experience_parallelism": 0.91,
            "experience_quality": 0.12,
            "loss_parallelism": 0.18,
            "loss_signal_quality": 0.22,
            "parameter_parallelism": 0.35,
            "hyperparameter_quality": 0.14,
        },
        execution_scores=make_execution_scores(
            simplicity=0.8,
            time_to_implement=0.78,
            failure_likelihood=0.2,
            dependency_load=0.15,
            measurement_speed=0.73,
            reversibility=0.76,
        ),
        evidence_confidence=0.87,
    )
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-llm",
                title="LLM scored",
            ),
            make_paper(
                "task-no-llm",
                title="No LLM score",
                inferred_axis_scores={"experience_parallelism": 0.9},
            ),
        ],
        llm_scores_by_gid={"task-llm": llm_scores},
        require_llm_scores=True,
    )
    assert snapshot.tasks_scored == 1
    assert len(snapshot.ranked_tasks) == 1
    assert snapshot.ranked_tasks[0].gid == "task-llm"


def test_task_ranking_dedupes_replicate_titles(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-ada",
                title="Ada",
                inferred_axis_scores={"experience_quality": 0.9},
            ),
            make_paper(
                "task-replicate-ada",
                title="Replicate Ada",
                inferred_axis_scores={"experience_quality": 0.85},
            ),
        ],
        limit=10,
    )

    gids = [task.gid for task in snapshot.ranked_tasks]
    assert "task-ada" in gids
    assert "task-replicate-ada" not in gids


def test_task_ranking_can_disable_title_dedup(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-ada",
                title="Ada",
                inferred_axis_scores={"experience_quality": 0.9},
            ),
            make_paper(
                "task-replicate-ada",
                title="Replicate Ada",
                inferred_axis_scores={"experience_quality": 0.85},
            ),
        ],
        limit=10,
        dedupe_titles=False,
    )

    gids = [task.gid for task in snapshot.ranked_tasks]
    assert "task-ada" in gids
    assert "task-replicate-ada" in gids


def test_snapshot_cache_wrappers_remain_available(monkeypatch, tmp_path, make_paper) -> None:
    records = [
        make_paper(
            "task-1",
            title="GPU actor throughput",
            inferred_axis_scores={"experience_parallelism": 0.9},
        )
    ]
    monkeypatch.setattr(scoring_module, "load_normalized_records", lambda _cache_path: records)

    dashboard = build_dashboard_snapshot_from_cache(tmp_path / "cache.ndjson")
    ranking = build_task_ranking_snapshot_from_cache(tmp_path / "cache.ndjson", limit=1)

    assert len(dashboard.ranked_axes) == 6
    assert ranking.tasks_scored == 1
    assert len(ranking.ranked_tasks) == 1


def test_task_leaderboards_include_overall_and_axis_lists(make_paper) -> None:
    snapshot = build_task_ranking_snapshot(
        [
            make_paper(
                "task-1",
                title="GPU actor throughput",
                notes="parallel rollout and learner throughput",
                inferred_axis_scores={"experience_parallelism": 0.9},
            ),
            make_paper(
                "task-2",
                title="Curriculum scheduler",
                notes="adaptive curriculum map selection",
                inferred_axis_scores={"experience_quality": 0.8},
            ),
        ],
        limit=None,
    )
    leaderboards = build_task_leaderboards(snapshot.ranked_tasks, top_n=1)

    assert len(leaderboards["top_overall"]) == 1
    top_by_axis = leaderboards["top_by_axis"]
    assert "experience_parallelism" in top_by_axis
    assert "experience_quality" in top_by_axis
    assert len(top_by_axis["experience_parallelism"]) == 1
