"""Balance and soak sweep tool for Overcooked."""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from typing import Sequence

from metta.games.games import GAMES
from metta.games.overcooked.audit import _combine_summaries, run_audit
from metta.games.overcooked.shipping import (
    ShippingGateProfile,
    evaluate_shipping_gates,
    get_release_scenarios,
    get_shipping_gate_profile,
)
from metta.games.overcooked.tooling import parse_int_csv, write_json_output


def _print_record(record: dict) -> None:
    scenario = record["scenario"]["name"]
    profile = record["scenario"]["profile_name"]
    agent_count = record["agent_count"]
    summary = record["scripted_summary"]
    passed = record["passed"]
    sps_floor = record["gate_profile_effective"]["min_avg_steps_per_s"]
    print(
        f"scenario={scenario} profile={profile} agents={agent_count} "
        f"served={summary['avg_orders_served']:.2f} expired={summary['avg_orders_expired']:.2f} "
        f"timeouts={summary['avg_action_timeouts']:.2f} "
        f"sps={summary['avg_steps_per_s']:.1f} sps_floor={sps_floor:.1f} passed={passed}"
    )


def _recommend_thresholds(records: Sequence[dict]) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[dict]] = {}
    for record in records:
        key = record["scenario"]["name"]
        grouped.setdefault(key, []).append(record["scripted_summary"])

    recommendations: dict[str, dict[str, float]] = {}
    for scenario_name, summaries in grouped.items():
        min_reward = min(summary["avg_reward_sum"] for summary in summaries)
        min_served = min(summary["avg_orders_served"] for summary in summaries)
        max_expired = max(summary["avg_orders_expired"] for summary in summaries)
        min_sps = min(summary["avg_steps_per_s"] for summary in summaries)
        recommendations[scenario_name] = {
            "min_avg_reward_sum": round(min_reward * 0.9, 2),
            "min_avg_orders_served": round(min_served * 0.95, 2),
            "max_avg_orders_expired": round(max_expired * 1.1, 2),
            "min_avg_steps_per_s": round(min_sps * 0.8, 1),
        }
    return recommendations


def _resolve_min_pass_rate(*, raw: float | None, enforce_gates: bool) -> float:
    """Default strict for gate-enforced runs, permissive for exploratory sweeps."""
    if raw is None:
        return 1.0 if enforce_gates else 0.0
    return raw


def _effective_gate_profile(
    *,
    profile: ShippingGateProfile,
    agent_count: int,
    scale_multi_agent_sps: bool,
) -> ShippingGateProfile:
    if not scale_multi_agent_sps or agent_count <= 1:
        return profile
    return replace(profile, min_avg_steps_per_s=profile.min_avg_steps_per_s / float(agent_count))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Overcooked balance/soak sweep across scenarios and agent counts.")
    parser.add_argument("--policy-uri", default=None)
    parser.add_argument("--baseline-policy-uri", default="metta://policy/random")
    parser.add_argument("--scenario-suite", default="default")
    parser.add_argument("--agent-counts", default="1,2,3,4")
    parser.add_argument("--seeds", default="7,11,13")
    parser.add_argument("--episodes-per-seed", type=int, default=2)
    parser.add_argument("--max-steps", type=int, default=300)
    parser.add_argument("--min-pass-rate", type=float, default=None)
    parser.add_argument("--enforce-gates", action="store_true")
    parser.add_argument(
        "--scale-multi-agent-sps",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Scale min_avg_steps_per_s floor by 1/agent_count for multi-agent sweeps (default: enabled).",
    )
    parser.add_argument("--require-completion", action="store_true")
    parser.add_argument("--recommend-thresholds", action="store_true")
    parser.add_argument("--output-json", default=None)
    args = parser.parse_args()

    min_pass_rate = _resolve_min_pass_rate(raw=args.min_pass_rate, enforce_gates=args.enforce_gates)
    if not 0.0 <= min_pass_rate <= 1.0:
        raise ValueError("min-pass-rate must be in [0, 1]")

    info = GAMES["overcooked"]
    policy_uri = args.policy_uri or info["policy_uri"]
    seeds = parse_int_csv(args.seeds, field_name="seeds")
    agent_counts = parse_int_csv(args.agent_counts, field_name="agent_counts")
    scenarios = get_release_scenarios(args.scenario_suite)

    records: list[dict] = []
    failures: list[str] = []
    total_checks = 0
    passed_checks = 0

    for agent_count in agent_counts:
        for scenario in scenarios:
            scripted_runs = [
                run_audit(
                    policy_uri=policy_uri,
                    variants=scenario.variants,
                    episodes=args.episodes_per_seed,
                    max_steps=args.max_steps,
                    num_agents=agent_count,
                    seed=seed,
                )
                for seed in seeds
            ]
            baseline_runs = [
                run_audit(
                    policy_uri=args.baseline_policy_uri,
                    variants=scenario.variants,
                    episodes=args.episodes_per_seed,
                    max_steps=args.max_steps,
                    num_agents=agent_count,
                    seed=seed,
                )
                for seed in seeds
            ]
            scripted = _combine_summaries(policy_uri=policy_uri, variants=scenario.variants, summaries=scripted_runs)
            baseline = _combine_summaries(
                policy_uri=args.baseline_policy_uri,
                variants=scenario.variants,
                summaries=baseline_runs,
            )
            profile = get_shipping_gate_profile(scenario.profile_name)
            effective_profile = _effective_gate_profile(
                profile=profile,
                agent_count=agent_count,
                scale_multi_agent_sps=args.scale_multi_agent_sps,
            )
            evaluation = evaluate_shipping_gates(scripted=scripted, random_baseline=baseline, profile=effective_profile)
            total_checks += 1
            if evaluation.passed:
                passed_checks += 1
            if args.require_completion and scripted.avg_steps < args.max_steps:
                failures.append(
                    f"{scenario.name} agents={agent_count}: avg_steps {scripted.avg_steps:.1f} < {args.max_steps}"
                )
            if args.enforce_gates and not evaluation.passed:
                for failure in evaluation.failures:
                    failures.append(f"{scenario.name} agents={agent_count}: {failure}")

            record = {
                "scenario": asdict(scenario),
                "agent_count": agent_count,
                "scripted_summary": asdict(scripted),
                "baseline_summary": asdict(baseline),
                "gate_profile": asdict(profile),
                "gate_profile_effective": asdict(effective_profile),
                "gate_evaluation": asdict(evaluation),
                "passed": evaluation.passed,
            }
            records.append(record)
            _print_record(record)

    pass_rate = passed_checks / total_checks if total_checks else 0.0
    print(f"overall_pass_rate={pass_rate:.2f}")
    print(f"min_pass_rate={min_pass_rate:.2f}")
    if pass_rate < min_pass_rate:
        failures.append(f"overall_pass_rate {pass_rate:.2f} < required {min_pass_rate:.2f}")

    recommendations = _recommend_thresholds(records) if args.recommend_thresholds else None
    if recommendations:
        for scenario_name, values in recommendations.items():
            print(
                "threshold_recommendation="
                f"{scenario_name} min_reward={values['min_avg_reward_sum']:.2f} "
                f"min_served={values['min_avg_orders_served']:.2f} "
                f"max_expired={values['max_avg_orders_expired']:.2f} "
                f"min_sps={values['min_avg_steps_per_s']:.1f}"
            )

    payload = {
        "scenario_suite": args.scenario_suite,
        "policy_uri": policy_uri,
        "baseline_policy_uri": args.baseline_policy_uri,
        "agent_counts": agent_counts,
        "seeds": seeds,
        "episodes_per_seed": args.episodes_per_seed,
        "max_steps": args.max_steps,
        "enforce_gates": args.enforce_gates,
        "scale_multi_agent_sps": args.scale_multi_agent_sps,
        "require_completion": args.require_completion,
        "overall_pass_rate": pass_rate,
        "min_pass_rate": min_pass_rate,
        "records": records,
        "recommendations": recommendations,
        "failures": failures,
        "passed": not failures,
    }
    if args.output_json:
        write_json_output(args.output_json, payload)

    if failures:
        for failure in failures:
            print(f"sweep_failure={failure}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
