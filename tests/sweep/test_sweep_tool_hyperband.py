"""Integration test for Hyperband helper wiring through SweepTool."""

from typing import Any

from metta.sweep.core import make_hyperband_sweep
from metta.sweep.parameter_config import ParameterConfig
from metta.sweep.schedulers.hyperband import HyperbandScheduler


def test_sweep_tool_hyperband_builds_scheduler(monkeypatch, tmp_path) -> None:
    import metta.tools.sweep as sweep_mod  # noqa: PLC0415

    class DummyStore:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def fetch_runs(self, filters: dict, limit: int | None = None):
            return []

        def init_run(self, *args: Any, **kwargs: Any):
            return None

        def update_run_summary(self, *args: Any, **kwargs: Any):
            return True

    class DummyDispatcher:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def dispatch(self, job):
            return "ok"

    captured: dict[str, Any] = {}

    class DummyController:
        def __init__(self, experiment_id, scheduler, dispatcher, store, config):
            captured["scheduler"] = scheduler
            captured["dispatcher"] = dispatcher
            captured["store"] = store
            captured["config"] = config

        def run(self, on_eval_completed=None):  # noqa: ARG002
            return 0

    monkeypatch.setattr(sweep_mod, "WandbStore", DummyStore)
    monkeypatch.setattr(sweep_mod, "LocalDispatcher", DummyDispatcher)
    monkeypatch.setattr(sweep_mod, "AdaptiveController", DummyController)

    tool = make_hyperband_sweep(
        name="hyperband.test",
        recipe="test.recipe",
        train_entrypoint="train",
        eval_entrypoint="evaluate",
        metric_key="test/metric",
        search_space={
            "trainer.optimizer.learning_rate": ParameterConfig(
                min=1e-4,
                max=1e-2,
                distribution="log_normal",
                mean=1e-3,
                scale="auto",
            )
        },
        min_resource=100,
        max_resource=300,
        reduction_factor=3,
        max_trials=6,
        num_parallel_trials=2,
    )

    tool.sweep_server_uri = ""
    tool.dispatcher_type = sweep_mod.DispatcherType.LOCAL
    tool.system.data_dir = tmp_path

    tool.invoke({})

    assert isinstance(captured.get("scheduler"), HyperbandScheduler)


def test_hyperband_hash_changes_with_budget_schedule() -> None:
    tool_a = make_hyperband_sweep(
        name="hyperband.hash.a",
        recipe="test.recipe",
        train_entrypoint="train",
        eval_entrypoint="evaluate",
        metric_key="test/metric",
        search_space={
            "trainer.optimizer.learning_rate": ParameterConfig(
                min=1e-4,
                max=1e-2,
                distribution="log_normal",
                mean=1e-3,
                scale="auto",
            )
        },
        min_resource=100,
        max_resource=300,
        reduction_factor=3,
    )
    tool_b = make_hyperband_sweep(
        name="hyperband.hash.b",
        recipe="test.recipe",
        train_entrypoint="train",
        eval_entrypoint="evaluate",
        metric_key="test/metric",
        search_space={
            "trainer.optimizer.learning_rate": ParameterConfig(
                min=1e-4,
                max=1e-2,
                distribution="log_normal",
                mean=1e-3,
                scale="auto",
            )
        },
        min_resource=100,
        max_resource=900,
        reduction_factor=3,
    )

    params_a, overrides_a = tool_a._split_search_space(tool_a.search_space)
    params_b, overrides_b = tool_b._split_search_space(tool_b.search_space)

    hash_a = tool_a._compute_sweep_config_hash(params_a, overrides_a)
    hash_b = tool_b._compute_sweep_config_hash(params_b, overrides_b)

    assert hash_a != hash_b
