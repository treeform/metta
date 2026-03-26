#!/usr/bin/env python3
"""Compare two or more cyborg policy runs side-by-side.

Usage:
    python cog-cyborg/scripts/compare_runs.py /tmp/cyborg-openai-v2 /tmp/cyborg-anthropic-v2
    python cog-cyborg/scripts/compare_runs.py --outlier-threshold 1.5 /tmp/run-a /tmp/run-b /tmp/run-c
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cog_cyborg.policy.helpers.benchmarking import (
    compare_runs,
    format_metric,
    summarize_run,
)


def discover_agent_dirs(run_dir: Path) -> list[Path]:
    """Find agent-N subdirectories inside a run directory."""
    candidates = sorted(run_dir.iterdir())
    agent_dirs = [
        d for d in candidates if d.is_dir() and (d / "experience_trace.jsonl").exists()
    ]
    if not agent_dirs:
        if (run_dir / "experience_trace.jsonl").exists():
            return [run_dir]
    return agent_dirs


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare cyborg policy runs")
    parser.add_argument(
        "run_dirs", nargs="+", type=Path, help="Run directories to compare"
    )
    parser.add_argument(
        "--outlier-threshold",
        "-t",
        type=float,
        default=2.0,
        help="Std devs from mean to consider outlier (default: 2.0)",
    )
    args = parser.parse_args()

    print("=" * 90)
    print(
        f"CYBORG RUN COMPARISON (outlier threshold: {args.outlier_threshold} std devs)"
    )
    print("=" * 90)

    for run_dir in args.run_dirs:
        if not run_dir.is_dir():
            print(f"\nSkipping {run_dir}: not a directory")
            continue

        agent_dirs = discover_agent_dirs(run_dir)
        if not agent_dirs:
            print(f"\nSkipping {run_dir}: no agent artifacts found")
            continue

        print(f"\n{'─' * 90}")
        print(f"  {run_dir.name}  ({len(agent_dirs)} agents)")
        print(f"{'─' * 90}")

        # Per-agent detail
        for d in agent_dirs:
            s = summarize_run(d)
            print(
                f"  {d.name:10s}  "
                f"steps={s.total_steps:>5}  "
                f"gens={s.generation_count:>3}  "
                f"reviews={s.review_count:>3}  "
                f"tokens={s.total_tokens:>10,}  "
                f"latency={s.total_latency_ms / 1000:>7.1f}s  "
                f"hearts={s.final_hearts}  "
                f"errors={s.errors}"
            )

        # Aggregate
        metrics = compare_runs(agent_dirs, outlier_threshold=args.outlier_threshold)
        print()
        print(f"  {'Metric':<22s}  {'Mean ± Std':>20s}")
        print(f"  {'─' * 22}  {'─' * 20}")
        for name, stats in metrics.items():
            print(f"  {name:<22s}  {format_metric(stats, fmt='.0f'):>20s}")

    # Side-by-side if multiple runs
    if len(args.run_dirs) >= 2:
        print()
        print("=" * 90)
        print("SIDE-BY-SIDE COMPARISON")
        print("=" * 90)

        run_metrics = {}
        for run_dir in args.run_dirs:
            agent_dirs = discover_agent_dirs(run_dir)
            if agent_dirs:
                run_metrics[run_dir.name] = compare_runs(
                    agent_dirs, outlier_threshold=args.outlier_threshold
                )

        if len(run_metrics) >= 2:
            names = list(run_metrics.keys())
            header = f"  {'Metric':<22s}" + "".join(f"  {n:>20s}" for n in names)
            print(header)
            print(f"  {'─' * 22}" + "".join(f"  {'─' * 20}" for _ in names))

            metric_names = list(next(iter(run_metrics.values())).keys())
            for metric_name in metric_names:
                row = f"  {metric_name:<22s}"
                for name in names:
                    stats = run_metrics[name][metric_name]
                    row += f"  {format_metric(stats, fmt='.0f'):>20s}"
                print(row)


if __name__ == "__main__":
    main()
