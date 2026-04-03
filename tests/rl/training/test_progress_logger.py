from __future__ import annotations

from types import SimpleNamespace

from metta.rl.training.progress_logger import ProgressLogger, _default_metric_label


class _PayloadSource:
    def __init__(self, payload: dict[str, float] | None) -> None:
        self._payload = payload

    def get_latest_payload(self) -> dict[str, float] | None:
        if self._payload is None:
            return None
        return self._payload.copy()


def test_progress_logger_merges_evaluator_metrics() -> None:
    progress_logger = ProgressLogger()
    progress_logger._context = SimpleNamespace(
        stats_reporter=_PayloadSource({"overview/reward": 0.5}),
        evaluator=_PayloadSource({"evaluator/external_length_mean": 42.0}),
    )

    assert progress_logger._latest_metrics() == {
        "overview/reward": 0.5,
        "evaluator/external_length_mean": 42.0,
    }


def test_progress_logger_handles_missing_sources() -> None:
    progress_logger = ProgressLogger()
    progress_logger._context = SimpleNamespace(
        stats_reporter=_PayloadSource(None),
        evaluator=_PayloadSource(None),
    )

    assert progress_logger._latest_metrics() == {}


def test_default_metric_label_preserves_env_team_scope() -> None:
    assert _default_metric_label("env_game/cogs/aligned.junction.held") == "cogs/aligned.junction.held"


def test_default_metric_label_keeps_non_env_leaf_name() -> None:
    assert _default_metric_label("evaluator/external_length_mean") == "external_length_mean"
