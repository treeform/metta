"""Tests for FictitiousCoplayConfig."""

from types import SimpleNamespace

import pytest

from metta.rl.curriculum.curriculum_component import CurriculumComponent, PolicyPoolComponent
from metta.rl.curriculum.fictitious_coplay import FictitiousCoplayConfig
from metta.rl.curriculum.pool_source import LeaderboardSource
from metta.rl.curriculum.types import CurriculumTask


class _MetricCurriculum:
    def get_task(self) -> CurriculumTask:
        return CurriculumTask(1, {})


class _StatsReporter:
    def __init__(self, payload):
        self._payload = payload

    def get_latest_payload(self):
        return self._payload


class _MetricComponent(CurriculumComponent):
    def _apply_task(self, task: CurriculumTask) -> None:
        pass


class TestFictitiousCoplayConfig:
    def test_get_trainer_components_returns_policy_pool_component(self):
        cfg = FictitiousCoplayConfig(
            target_policy="collaborator_0",
            pool_sources=[LeaderboardSource(season="test:v1", top_n=5)],
        )
        components = cfg.get_trainer_components()
        assert len(components) == 1
        assert isinstance(components[0], PolicyPoolComponent)

    def test_default_feedback_metric(self):
        cfg = FictitiousCoplayConfig(target_policy="collab")
        assert cfg.feedback_metric == "experience/episode_return"

    def test_custom_feedback_metric(self):
        cfg = FictitiousCoplayConfig(
            target_policy="collab",
            feedback_metric="env_collective/cogs/aligned.junction.held",
        )
        components = cfg.get_trainer_components()
        component = components[0]
        assert isinstance(component, PolicyPoolComponent)
        assert component._feedback_metric == "env_collective/cogs/aligned.junction.held"


def test_curriculum_component_requires_configured_feedback_metric() -> None:
    component = _MetricComponent(_MetricCurriculum(), "episode_return", "test")
    component.register(SimpleNamespace(stats_reporter=_StatsReporter({"other_metric": 1.0})))

    with pytest.raises(KeyError):
        component._read_metric()
