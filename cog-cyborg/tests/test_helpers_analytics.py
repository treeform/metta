from __future__ import annotations

import json
import tempfile
from pathlib import Path

from cog_cyborg.policy.helpers.benchmarking import (
    compare_runs,
    compute_metric_stats,
    filter_outliers,
    format_metric,
    load_jsonl,
    summarize_run,
)
from cog_cyborg.policy.helpers.cost_tracking import CostTracker


class TestCostTracker:
    def test_empty(self):
        tracker = CostTracker()
        assert tracker.total_calls == 0
        assert tracker.total_tokens == 0

    def test_record_usage(self):
        tracker = CostTracker()
        tracker.record(input_tokens=100, output_tokens=50, latency_ms=200.0)
        tracker.record(input_tokens=80, output_tokens=40, latency_ms=150.0)
        assert tracker.total_calls == 2
        assert tracker.total_input_tokens == 180
        assert tracker.total_output_tokens == 90
        assert tracker.total_tokens == 270
        assert tracker.total_latency_ms == 350.0

    def test_record_from_metadata(self):
        tracker = CostTracker()
        tracker.record_from_metadata(
            {
                "input_tokens": 500,
                "output_tokens": 200,
                "api_latency_ms": 1200.0,
                "model": "claude-sonnet",
                "trigger_name": "runtime_oscillation",
            }
        )
        assert tracker.total_calls == 1
        assert tracker.total_tokens == 700

    def test_summary(self):
        tracker = CostTracker()
        tracker.record(input_tokens=100, output_tokens=50)
        summary = tracker.summary()
        assert summary["total_calls"] == 1
        assert summary["total_tokens"] == 150

    def test_summary_by_model(self):
        tracker = CostTracker()
        tracker.record(input_tokens=100, output_tokens=50, model="claude")
        tracker.record(input_tokens=200, output_tokens=100, model="gpt-4")
        tracker.record(input_tokens=150, output_tokens=75, model="claude")
        by_model = tracker.summary_by_model()
        assert by_model["claude"]["calls"] == 2
        assert by_model["claude"]["total_tokens"] == 375
        assert by_model["gpt-4"]["calls"] == 1

    def test_reset(self):
        tracker = CostTracker()
        tracker.record(input_tokens=100, output_tokens=50)
        tracker.reset()
        assert tracker.total_calls == 0
        assert tracker.total_tokens == 0

    def test_elapsed_time(self):
        tracker = CostTracker()
        tracker.start_timer()
        assert tracker.elapsed_seconds >= 0.0

    def test_handles_none_metadata_values(self):
        tracker = CostTracker()
        tracker.record_from_metadata(
            {
                "input_tokens": None,
                "output_tokens": None,
                "api_latency_ms": None,
            }
        )
        assert tracker.total_tokens == 0
        assert tracker.total_latency_ms == 0.0


class TestFilterOutliers:
    def test_no_outliers(self):
        values = [10.0, 11.0, 10.5, 10.2, 10.8]
        filtered, removed = filter_outliers(values, threshold=2.0)
        assert removed == 0
        assert len(filtered) == 5

    def test_removes_outlier(self):
        values = [10.0, 10.1, 9.9, 10.0, 10.2, 9.8, 10.0, 500.0]
        filtered, removed = filter_outliers(values, threshold=2.0)
        assert removed >= 1
        assert 500.0 not in filtered

    def test_too_few_values(self):
        values = [5.0, 100.0]
        filtered, removed = filter_outliers(values, threshold=2.0)
        assert removed == 0
        assert filtered == values

    def test_zero_std_dev(self):
        values = [5.0, 5.0, 5.0]
        filtered, removed = filter_outliers(values, threshold=2.0)
        assert removed == 0


class TestMetricStats:
    def test_basic_stats(self):
        stats = compute_metric_stats([10.0, 20.0, 30.0])
        assert stats.n == 3
        assert stats.mean == 20.0
        assert stats.min_val == 10.0
        assert stats.max_val == 30.0

    def test_empty(self):
        stats = compute_metric_stats([])
        assert stats.n == 0
        assert stats.mean is None


class TestFormatMetric:
    def test_basic(self):
        stats = compute_metric_stats([10.0, 20.0, 30.0])
        result = format_metric(stats)
        assert "20.0" in result

    def test_empty(self):
        stats = compute_metric_stats([])
        assert format_metric(stats) == "N/A"


class TestLoadJsonl:
    def test_loads_records(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(json.dumps({"step": 1, "action": "move_north"}) + "\n")
            f.write(json.dumps({"step": 2, "action": "move_south"}) + "\n")
            path = Path(f.name)
        records = load_jsonl(path)
        assert len(records) == 2
        assert records[0]["step"] == 1
        path.unlink()

    def test_missing_file(self):
        records = load_jsonl(Path("/nonexistent/file.jsonl"))
        assert records == []


class TestSummarizeRun:
    def test_summarizes_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact_dir = Path(tmp)

            gen_path = artifact_dir / "pilot_generation.jsonl"
            gen_path.write_text(
                json.dumps(
                    {
                        "step": 0,
                        "success": True,
                        "metadata": {
                            "input_tokens": 1000,
                            "output_tokens": 500,
                            "api_latency_ms": 800.0,
                        },
                    }
                )
                + "\n"
                + json.dumps(
                    {
                        "step": 50,
                        "success": True,
                        "metadata": {
                            "input_tokens": 900,
                            "output_tokens": 400,
                            "api_latency_ms": 600.0,
                        },
                    }
                )
                + "\n"
            )

            decision_path = artifact_dir / "decision_log.jsonl"
            decision_path.write_text(
                json.dumps(
                    {
                        "trigger_name": "runtime_oscillation",
                        "metadata": {
                            "input_tokens": 200,
                            "output_tokens": 100,
                            "api_latency_ms": 300.0,
                        },
                    }
                )
                + "\n"
            )

            trace_path = artifact_dir / "experience_trace.jsonl"
            traces = [
                json.dumps({"step": i, "agent_id": 0, "metadata": {"heart": i // 10}})
                for i in range(100)
            ]
            trace_path.write_text("\n".join(traces) + "\n")

            summary = summarize_run(artifact_dir)
            assert summary.generation_count == 2
            assert summary.review_count == 1
            assert summary.total_input_tokens == 2100
            assert summary.total_output_tokens == 1000
            assert summary.total_steps == 100
            assert summary.review_triggers == {"runtime_oscillation": 1}

    def test_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = summarize_run(Path(tmp))
            assert summary.total_steps == 0
            assert summary.generation_count == 0


class TestCompareRuns:
    def test_compares_two_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            for run_id in range(2):
                run_dir = Path(tmp) / f"run_{run_id}"
                run_dir.mkdir()
                (run_dir / "pilot_generation.jsonl").write_text(
                    json.dumps(
                        {
                            "step": 0,
                            "success": True,
                            "metadata": {
                                "input_tokens": 1000 + run_id * 200,
                                "output_tokens": 500,
                            },
                        }
                    )
                    + "\n"
                )
                traces = [
                    json.dumps({"step": i, "metadata": {}})
                    for i in range(50 + run_id * 10)
                ]
                (run_dir / "experience_trace.jsonl").write_text(
                    "\n".join(traces) + "\n"
                )

            run_dirs = [Path(tmp) / f"run_{i}" for i in range(2)]
            metrics = compare_runs(run_dirs)
            assert metrics["total_tokens"].n == 2
            assert metrics["total_steps"].n == 2
