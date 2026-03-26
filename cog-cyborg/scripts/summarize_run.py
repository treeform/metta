#!/usr/bin/env python3
"""Summarize a single cyborg policy run from its artifact directory.

Usage:
    python cog-cyborg/scripts/summarize_run.py /tmp/cyborg-openai-v2/agent-0
    python cog-cyborg/scripts/summarize_run.py /tmp/cyborg-anthropic-v2/agent-*
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cog_cyborg.policy.helpers.benchmarking import summarize_run


def _pct(n: int, total: int) -> str:
    return f"{n / total * 100:.0f}%" if total > 0 else "-"


def main() -> None:
    if len(sys.argv) < 2:
        print(
            f"Usage: {sys.argv[0]} <artifact_dir> [artifact_dir ...]", file=sys.stderr
        )
        sys.exit(1)

    for arg in sys.argv[1:]:
        artifact_dir = Path(arg)
        if not artifact_dir.is_dir():
            print(f"Skipping {arg}: not a directory", file=sys.stderr)
            continue

        s = summarize_run(artifact_dir)
        label = f"{artifact_dir.parent.name}/{artifact_dir.name}"

        print(f"\n{'=' * 70}")
        print(f"  {label}")
        print(f"{'=' * 70}")

        # Core counts
        print(f"  steps:              {s.total_steps}")
        print(f"  generations:        {s.generation_count}")
        print(f"  reviews:            {s.review_count}")
        hearts_detail = (
            f"peak: {s.peak_heart_total}, progress events: {s.heart_progress_events}"
        )
        print(f"  final hearts:       {s.final_hearts}  ({hearts_detail})")
        print(f"  errors:             {s.errors}")

        # Economy
        growth = s.final_resource_units - s.start_resource_units
        print(f"\n  {'ECONOMY':─<40}")
        res_line = f"{s.start_resource_units} -> {s.final_resource_units} (peak: {s.peak_resource_units}, +{growth})"
        print(f"  resources:          {res_line}")
        print(f"  resources seen:     {s.resource_types_seen_final}/4")
        print(
            f"  friendly junctions: {s.friendly_junctions_final} (peak: {s.peak_friendly_junctions})"
        )

        # Tokens
        print(f"\n  {'TOKENS':─<40}")
        print(f"  total:              {s.total_tokens:,}")
        print(f"    input:            {s.total_input_tokens:,}")
        print(f"    output:           {s.total_output_tokens:,}")
        print(f"  avg input/gen:      {s.avg_input_tokens_per_gen:,.0f}")
        print(f"  avg output/gen:     {s.avg_output_tokens_per_gen:,.0f}")
        print(f"  total latency:      {s.total_latency_ms / 1000:.1f}s")

        # Stop reasons
        if s.stop_reasons:
            print(f"\n  {'STOP REASONS':─<40}")
            for reason, count in sorted(s.stop_reasons.items(), key=lambda x: -x[1]):
                print(f"    {reason:30s}  {count}")

        # Validation retries
        if s.total_validation_retries > 0:
            print(f"\n  {'VALIDATION RETRIES':─<40}")
            print(f"  total retries:      {s.total_validation_retries}")
            retry_pct = _pct(s.generations_with_retries, s.generation_count)
            print(f"  gens with retries:  {s.generations_with_retries} ({retry_pct})")

        # Review details
        print(f"\n  {'REVIEWS':─<40}")
        print(
            f"  policy updates:     {s.policy_updates} ({_pct(s.policy_updates, s.review_count)} of reviews)"
        )
        print(f"  scratchpad updates: {s.scratchpad_updates}")
        print(f"  plan updates:       {s.plan_updates}")
        print(f"  review no-ops:      {s.review_none_count}")
        print(f"  review errors:      {s.review_errors}")
        if s.review_triggers:
            print("  triggers:")
            for trigger, count in sorted(
                s.review_triggers.items(), key=lambda x: -x[1]
            ):
                print(f"    {trigger:30s}  {count}")
        if s.review_actions:
            print("  actions:")
            for action, count in sorted(s.review_actions.items(), key=lambda x: -x[1]):
                print(f"    {action:30s}  {count}")

        # Role timeline
        if s.role_steps:
            print(f"\n  {'ROLE DISTRIBUTION':─<40}")
            for role, steps in sorted(s.role_steps.items(), key=lambda x: -x[1]):
                bar = "#" * max(1, steps * 30 // s.total_steps)
                print(
                    f"    {role:15s}  {steps:>5} steps ({_pct(steps, s.total_steps):>4}) {bar}"
                )

        # Objective timeline
        if s.objective_steps:
            print(f"\n  {'OBJECTIVE DISTRIBUTION':─<40}")
            print(f"  transitions:        {s.objective_transitions}")
            for obj, steps in sorted(s.objective_steps.items(), key=lambda x: -x[1]):
                bar = "#" * max(1, steps * 30 // s.total_steps)
                print(
                    f"    {obj:25s}  {steps:>5} steps ({_pct(steps, s.total_steps):>4}) {bar}"
                )

        # Goal stability
        print(f"\n  {'STABILITY':─<40}")
        print(f"  distinct goals:     {s.distinct_goals}")
        print(
            f"  distinct targets:   {s.distinct_target_entities} entities, {s.distinct_target_regions} regions"
        )
        print(
            f"  steps w/ target:    {s.steps_with_target_entity} entity, {s.steps_with_target_region} region"
        )

        # Resource bias
        if s.resource_bias_steps:
            print(f"\n  {'RESOURCE BIAS':─<40}")
            for bias, steps in sorted(
                s.resource_bias_steps.items(), key=lambda x: -x[1]
            ):
                print(
                    f"    {bias:15s}  {steps:>5} steps ({_pct(steps, s.total_steps):>4})"
                )

        # Stagnation
        stag = s.stagnation
        print(f"\n  {'STAGNATION':─<40}")
        stalled_pct = f"{stag.stalled_fraction * 100:.0f}%"
        print(
            f"  stalled steps:      {stag.total_stalled_steps} ({stalled_pct} of run)"
        )
        print(f"  stall periods:      {stag.num_stall_periods}")
        print(f"  longest stall:      {stag.longest_stall_duration} steps", end="")
        if stag.longest_stall_objective:
            print(f" (during {stag.longest_stall_objective})", end="")
        print()
        print(f"  peak no-progress:   {stag.peak_steps_since_progress} steps")
        if stag.stalls_by_objective:
            print("  stalled by objective:")
            for obj, steps in sorted(
                stag.stalls_by_objective.items(), key=lambda x: -x[1]
            ):
                print(f"    {obj:25s}  {steps:>5} steps")


if __name__ == "__main__":
    main()
