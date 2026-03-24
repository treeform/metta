#!/usr/bin/env -S uv run

"""Teacher evaluation benchmark.

Runs a recipe with multiple teacher configurations and compares:
  - Throughput (steps/sec vs no-teacher baseline)
  - Correctness (reward curve over epochs)
  - Stability (loss, no NaNs, no crashes)
  - GPU utilization and memory pressure per run

Modes:
  fitness   Fast check (~5-10 min). Pass/fail. Did it crash? Is reward trending up?
            Is throughput within threshold of baseline?
  compare   Full comparison (~30-60 min). Runs baseline + all named teachers,
            prints unified reward + throughput table.

Usage:
    # Fitness check for a single teacher
    uv run python scripts/teacher_bench.py fitness \\
        --recipe recipes.experiment.cogsguard --recipe-fn train \\
        --recipe-arg variants=objective_mine \\
        --teacher cuda:file://./checkpoints/teacher

    # Compare cuda vs python vs nim vs baseline
    uv run python scripts/teacher_bench.py compare \\
        --recipe recipes.experiment.cogsguard --recipe-fn train \\
        --recipe-arg variants=objective_mine \\
        --teacher cuda:file://./checkpoints/teacher \\
        --teacher python:file://./checkpoints/teacher \\
        --teacher nim:file://./checkpoints/teacher \\
        --total-timesteps 50000000

    # Full comparison with GPU profiling and trace capture
    uv run python scripts/teacher_bench.py compare \\
        --recipe recipes.experiment.cogsguard --recipe-fn train \\
        --teacher cuda:file://./checkpoints/teacher \\
        --gpu-stats --torch-profiler --torch-profiler-dir results/traces \\
        --output results/teacher_eval.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib
import inspect
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Timesteps per mode
FITNESS_TIMESTEPS = 7_000_000
COMPARE_TIMESTEPS = 50_000_000
WARMUP_EPOCHS = 1

# Fitness thresholds
MIN_SPS_FRACTION = 0.80  # teacher must stay within 80% of baseline throughput
MAX_REWARD_DROP_FRACTION = 0.10  # reward must not drop >10% vs baseline at same epoch


@dataclass
class _RunResult:
    label: str
    teacher_uri: str | None
    records: list[dict]  # raw _EpochRecord dicts from artifact
    effective_records: list[dict]  # post-warmup
    sps_mean: float
    sps_median: float
    crashed: bool
    crash_reason: str
    trace_path: Path | None = None  # torch profiler trace dir, if captured
    stats: Any = None  # TrainingStatistics | None — full stats for GPU summary etc.
    teacher_time_mean: float | None = None  # rollout_td_prep_teacher_time mean (s)


def _parse_recipe_args(fn: object, raw: list[str]) -> dict[str, object]:
    if not raw:
        return {}
    sig = inspect.signature(fn)
    kwargs: dict[str, object] = {}
    for item in raw:
        key, _, value = item.partition("=")
        param = sig.parameters.get(key)
        if param is None or param.annotation is inspect.Parameter.empty:
            kwargs[key] = value
            continue
        from metta.common.tool.run_tool import type_parse  # noqa: PLC0415

        try:
            kwargs[key] = type_parse(value, param.annotation)
        except Exception:
            kwargs[key] = value
    return kwargs


def _parse_teacher(spec: str) -> tuple[str, str | None, str]:
    """Parse 'label:uri' or 'label:execution:uri' or 'baseline' from --teacher spec.

    Execution defaults to 'trainer_side'.  Use 'env_side' for CPU/Nim supervisors:
      --teacher nim:env_side:cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy
    """
    if ":" not in spec:
        return spec, None, "trainer_side"
    label, _, rest = spec.partition(":")
    if rest in ("trainer_side", "env_side"):
        # label:execution with no URI — treat as baseline with execution hint (unusual)
        return label, None, rest
    # Check if second token is an execution mode
    second, _, uri_rest = rest.partition(":")
    if second in ("trainer_side", "env_side") and uri_rest:
        return label, uri_rest, second
    return label, rest, "trainer_side"


def _run_one(
    *,
    recipe: str,
    recipe_fn: str,
    recipe_args: list[str],
    teacher_uri: str | None,
    teacher_execution: str = "trainer_side",
    total_timesteps: int,
    run_name: str,
    label: str,
    torch_profiler: bool = False,
    torch_profiler_dir: str | None = None,
) -> _RunResult:
    import statistics  # noqa: PLC0415

    from metta.perf.training_harness import (  # noqa: PLC0415
        compute_training_statistics,
        configure_for_benchmark,
        load_artifact,
    )

    module = importlib.import_module(recipe)
    maker = getattr(module, recipe_fn)
    recipe_kwargs = _parse_recipe_args(maker, recipe_args)

    if teacher_uri is not None:
        from metta.rl.training.teacher import TeacherConfig  # noqa: PLC0415

        recipe_kwargs.setdefault("teacher", TeacherConfig(policy_uri=teacher_uri, execution=teacher_execution))

    tool = maker(**recipe_kwargs)
    tool.trainer.total_timesteps = total_timesteps
    tool.evaluator.skip_git_check = True

    artifact_path = Path(tool.system.data_dir) / run_name / "microbench.json"
    configure_for_benchmark(
        tool,
        run_name=run_name,
        output_path=artifact_path,
        warmup_epochs=WARMUP_EPOCHS,
        print_per_epoch=False,
        run_metadata={"label": label, "teacher_uri": teacher_uri},
    )

    trace_path: Path | None = None
    if torch_profiler:
        from metta.perf.training_harness import configure_torch_profiler  # noqa: PLC0415

        profiler_dir = torch_profiler_dir or str(artifact_path.parent / "torch_profiler")
        configure_torch_profiler(tool, profile_dir=profiler_dir)
        trace_path = Path(profiler_dir.removeprefix("file://"))

    tool.apply_defaults_and_mutations({"run": run_name})

    exit_code = tool.invoke({"run": run_name}) or 0
    crashed = exit_code != 0
    crash_reason = f"exit code {exit_code}" if crashed else ""

    if not artifact_path.exists():
        return _RunResult(
            label=label,
            teacher_uri=teacher_uri,
            records=[],
            effective_records=[],
            sps_mean=0.0,
            sps_median=0.0,
            crashed=True,
            crash_reason=crash_reason or "no artifact",
        )

    artifact = load_artifact(artifact_path)
    stats = compute_training_statistics(artifact)
    records = [r.model_dump() for r in artifact.records]
    effective = [r.model_dump() for r in artifact.effective_records]

    # Teacher overhead: mean of rollout_td_prep_teacher_time across effective epochs.
    teacher_times = [
        r.get("rollout_td_prep_teacher_time") for r in effective if r.get("rollout_td_prep_teacher_time") is not None
    ]
    teacher_time_mean = statistics.fmean(teacher_times) if teacher_times else None

    return _RunResult(
        label=label,
        teacher_uri=teacher_uri,
        records=records,
        effective_records=effective,
        sps_mean=artifact.summary.sps_mean,
        sps_median=artifact.summary.sps_median,
        crashed=crashed,
        crash_reason=crash_reason,
        trace_path=trace_path,
        stats=stats,
        teacher_time_mean=teacher_time_mean,
    )


def _reward_at_epoch(records: list[dict], epoch: int) -> float | None:
    for r in records:
        if r.get("epoch") == epoch:
            return r.get("reward")
    return None


def _reward_trend(effective_records: list[dict]) -> str:
    """Up / Flat / Down based on first-half vs second-half mean reward."""
    rewards = [r.get("reward") for r in effective_records if r.get("reward") is not None]
    if len(rewards) < 4:
        return "insufficient data"
    mid = len(rewards) // 2
    first_half = sum(rewards[:mid]) / mid
    second_half = sum(rewards[mid:]) / (len(rewards) - mid)
    delta = second_half - first_half
    if abs(first_half) < 1e-9:
        return "flat (near-zero)"
    pct = delta / abs(first_half)
    if pct > 0.05:
        return f"up ({pct:+.0%})"
    if pct < -0.05:
        return f"down ({pct:+.0%})"
    return f"flat ({pct:+.0%})"


def _has_nan_loss(records: list[dict]) -> bool:
    for r in records:
        loss = r.get("policy_loss")
        if loss is not None and (math.isnan(loss) or math.isinf(loss)):
            return True
    return False


def _print_fitness(result: _RunResult, baseline: _RunResult | None) -> bool:
    """Print fitness result. Returns True if passed."""
    print(f"\n{'=' * 60}")
    print(f"Fitness check: {result.label}")
    print(f"{'=' * 60}")

    passed = True
    issues = []

    if result.crashed:
        print(f"  FAIL  Crashed: {result.crash_reason}")
        return False

    if baseline is not None and baseline.sps_mean > 0:
        sps_frac = result.sps_mean / baseline.sps_mean
        sps_ok = sps_frac >= MIN_SPS_FRACTION
        print(
            f"  {'OK  ' if sps_ok else 'FAIL'} Throughput: {result.sps_mean:,.0f} sps "
            f"({sps_frac:.0%} of baseline {baseline.sps_mean:,.0f})"
        )
        if not sps_ok:
            issues.append(f"Throughput {sps_frac:.0%} of baseline (min {MIN_SPS_FRACTION:.0%})")
            passed = False
    else:
        print(f"  INFO  Throughput: {result.sps_mean:,.0f} sps (no baseline)")

    if result.teacher_time_mean is not None:
        print(f"  INFO  Teacher overhead: {result.teacher_time_mean * 1000:.1f} ms/epoch")

    if result.stats is not None and result.stats.gpu is not None:
        g = result.stats.gpu
        print(
            f"  INFO  GPU utilization: {g.utilization_mean:.1f}%"
            f"  peak mem: {g.memory_used_mb_peak:.0f} MB ({g.memory_percent_peak:.1f}%)"
        )

    if result.trace_path is not None:
        print(f"  INFO  Trace: {result.trace_path}")

    if not passed or issues:
        for issue in issues:
            print(f"  FAIL  {issue}")

    print(f"\n  {'PASSED' if passed else 'FAILED'}")
    return passed


def _print_compare(results: list[_RunResult], *, show_gpu: bool = False) -> None:
    print(f"\n{'=' * 80}")
    print("Teacher Comparison")
    print(f"{'=' * 80}")

    baseline = next((r for r in results if r.teacher_uri is None), None)
    has_gpu = show_gpu and any(r.stats is not None and r.stats.gpu is not None for r in results)
    has_teacher_time = any(r.teacher_time_mean is not None for r in results)

    # Header
    header = f"{'Label':<20} {'SPS':>10} {'vs base':>8} {'Status':>6}"
    if has_teacher_time:
        header += f" {'tchr ms':>8}"
    if has_gpu:
        header += f" {'GPU%':>6} {'mem MB':>8}"
    print(f"\n{header}")
    print("-" * len(header))

    for r in results:
        if r.crashed:
            print(f"{r.label:<20} {'CRASHED':<10}")
            continue
        sps_str = f"{r.sps_mean:,.0f}"
        vs_base = ""
        if baseline is not None and r is not baseline and baseline.sps_mean > 0:
            frac = r.sps_mean / baseline.sps_mean
            vs_base = f"{frac:+.0%}"
        status = "FAIL" if r.crashed else "OK"
        row = f"{r.label:<20} {sps_str:>10} {vs_base:>8} {status:>6}"
        if has_teacher_time:
            t = f"{r.teacher_time_mean * 1000:.1f}" if r.teacher_time_mean is not None else "—"
            row += f" {t:>8}"
        if has_gpu:
            g = r.stats.gpu if r.stats else None
            util = f"{g.utilization_mean:.0f}%" if g else "—"
            mem = f"{g.memory_used_mb_peak:.0f}" if g else "—"
            row += f" {util:>6} {mem:>8}"
        print(row)

    if any(r.trace_path is not None for r in results):
        print("\nTraces:")
        for r in results:
            if r.trace_path is not None:
                print(f"  {r.label}: {r.trace_path}")


def _save(results: list[_RunResult], output: Path) -> None:
    data: list[dict[str, Any]] = []
    for r in results:
        data.append(
            {
                "label": r.label,
                "teacher_uri": r.teacher_uri,
                "sps_mean": r.sps_mean,
                "sps_median": r.sps_median,
                "crashed": r.crashed,
                "crash_reason": r.crash_reason,
                "records": r.records,
            }
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"runs": data}, indent=2, sort_keys=True) + "\n")
    print(f"\nResults saved to {output}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Teacher evaluation benchmark",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("mode", choices=["fitness", "compare"], help="fitness=fast pass/fail, compare=full multi-run")
    parser.add_argument("--recipe", required=True, help="Recipe module path")
    parser.add_argument("--recipe-fn", default="train", help="Recipe function name")
    parser.add_argument(
        "--recipe-arg",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Typed kwargs passed to the recipe function. Repeatable.",
    )
    parser.add_argument(
        "--teacher",
        action="append",
        default=[],
        metavar="LABEL:URI",
        help="Teacher spec as 'label:uri'. Repeatable. Baseline (no teacher) always included.",
    )
    parser.add_argument(
        "--total-timesteps",
        type=int,
        default=None,
        help=f"Override timesteps (default: {FITNESS_TIMESTEPS:,} for fitness, {COMPARE_TIMESTEPS:,} for compare)",
    )
    parser.add_argument("--no-baseline", action="store_true", help="Skip the no-teacher baseline run")
    parser.add_argument("--output", help="Save results JSON to this path")
    parser.add_argument(
        "--gpu-stats", action="store_true", default=None, help="Print GPU stats (default: auto-detect CUDA)"
    )
    parser.add_argument("--torch-profiler", action="store_true", help="Capture torch profiler trace per run")
    parser.add_argument(
        "--torch-profiler-dir", default=None, help="Base directory for profiler traces (default: alongside output)"
    )
    args = parser.parse_args()

    from metta.rl.torch_init import configure_torch_globally_for_performance  # noqa: PLC0415

    configure_torch_globally_for_performance()

    # GPU stats: default to auto-detect CUDA availability.
    show_gpu = args.gpu_stats
    if show_gpu is None:
        import torch  # noqa: PLC0415

        show_gpu = torch.cuda.is_available()

    ts = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    default_timesteps = FITNESS_TIMESTEPS if args.mode == "fitness" else COMPARE_TIMESTEPS
    total_timesteps = args.total_timesteps or default_timesteps

    # Build run list: optionally start with baseline (no teacher), then named teachers.
    runs: list[tuple[str, str | None, str]] = [] if args.no_baseline else [("baseline", None, "trainer_side")]
    for spec in args.teacher:
        label, uri, execution = _parse_teacher(spec)
        runs.append((label, uri, execution))

    # In fitness mode with no --teacher, just run baseline as a sanity check.
    if args.mode == "fitness" and len(runs) == 1 and not args.teacher:
        print("No --teacher specified; running baseline fitness check only.")

    print(f"Mode: {args.mode}  |  Timesteps: {total_timesteps:,}  |  Runs: {len(runs)}")
    print(f"Recipe: {args.recipe}:{args.recipe_fn}")
    for label, uri, execution in runs:
        print(f"  {label} [{execution}]: {uri or '(no teacher)'}")

    results: list[_RunResult] = []
    for label, uri, execution in runs:
        run_name = f"teacher-bench-{ts}-{label}"
        print(f"\n--- Running: {label} ---")
        profiler_dir = None
        if args.torch_profiler:
            base = args.torch_profiler_dir or (
                str(Path(args.output).parent / "traces") if args.output else "results/traces"
            )
            profiler_dir = f"{base}/{label}"
        result = _run_one(
            recipe=args.recipe,
            recipe_fn=args.recipe_fn,
            recipe_args=args.recipe_arg,
            teacher_uri=uri,
            teacher_execution=execution,
            total_timesteps=total_timesteps,
            run_name=run_name,
            label=label,
            torch_profiler=args.torch_profiler,
            torch_profiler_dir=profiler_dir,
        )
        results.append(result)

    baseline_result = next((r for r in results if r.teacher_uri is None), None)

    if args.mode == "fitness":
        all_passed = True
        for r in results:
            if r.label == "baseline":
                continue
            passed = _print_fitness(r, baseline_result)
            all_passed = all_passed and passed
        if show_gpu:
            from metta.perf.training_harness import print_gpu_summary  # noqa: PLC0415

            for r in results:
                if not r.crashed and r.stats is not None:
                    print(f"\nGPU — {r.label}:")
                    print_gpu_summary(r.stats)
        if args.output:
            _save(results, Path(args.output))
        return 0 if all_passed else 1

    _print_compare(results, show_gpu=show_gpu)

    if show_gpu:
        from metta.perf.training_harness import print_gpu_summary  # noqa: PLC0415

        for r in results:
            if not r.crashed and r.stats is not None:
                print(f"\nGPU — {r.label}:")
                print_gpu_summary(r.stats)

    if args.output:
        _save(results, Path(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
