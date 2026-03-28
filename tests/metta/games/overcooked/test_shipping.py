"""Shipping gate coverage tests for Overcooked headless audits."""

from metta.games.games import GAMES
from metta.games.overcooked.audit import run_audit
from metta.games.overcooked.shipping import (
    GateEvaluation,
    compute_medal_name,
    evaluate_release_suite,
    evaluate_shipping_gates,
    get_release_scenarios,
    get_shipping_gate_profile,
)


def test_overcooked_shipping_profile_defaults_are_available() -> None:
    profile = get_shipping_gate_profile("default")
    assert profile.min_avg_orders_served > 0
    assert profile.max_avg_orders_expired > 0
    assert profile.min_star_rating >= 1


def test_compute_medal_name_maps_stars() -> None:
    class _Summary:
        avg_reward_sum = 0.0
        avg_orders_arrived = 10.0
        avg_orders_served = 8.0
        avg_orders_expired = 1.0
        avg_steps_per_s = 9999.0

    assert compute_medal_name(_Summary()) == "gold"


def test_overcooked_release_scenarios_default_suite_available() -> None:
    scenarios = get_release_scenarios("default")
    assert len(scenarios) >= 3
    assert scenarios[0].name == "default"


def test_scripted_policy_passes_default_shipping_gates() -> None:
    info = GAMES["overcooked"]
    scripted = run_audit(
        policy_uri=info["policy_uri"],
        episodes=3,
        max_steps=300,
        num_agents=1,
        seed=7,
    )
    random_baseline = run_audit(
        policy_uri="metta://policy/random",
        episodes=3,
        max_steps=300,
        num_agents=1,
        seed=7,
    )

    evaluation = evaluate_shipping_gates(
        scripted=scripted,
        random_baseline=random_baseline,
        profile=get_shipping_gate_profile("default"),
    )
    assert evaluation.passed, "\n".join(evaluation.failures)


def test_hard_variant_passes_hard_shipping_profile() -> None:
    info = GAMES["overcooked"]
    scripted = run_audit(
        policy_uri=info["policy_uri"],
        variants=["hard", "tight_hub"],
        episodes=2,
        max_steps=300,
        num_agents=1,
        seed=11,
    )
    random_baseline = run_audit(
        policy_uri="metta://policy/random",
        variants=["hard", "tight_hub"],
        episodes=2,
        max_steps=300,
        num_agents=1,
        seed=11,
    )
    evaluation = evaluate_shipping_gates(
        scripted=scripted,
        random_baseline=random_baseline,
        profile=get_shipping_gate_profile("hard"),
    )
    assert evaluation.passed, "\n".join(evaluation.failures)


def test_release_suite_evaluation_requires_minimum_pass_rate() -> None:
    scenarios = get_release_scenarios("default")
    scenario_evaluations_with_failure = [
        (scenarios[0], GateEvaluation(profile_name="default", star_rating=2, failures=[])),
        (scenarios[1], GateEvaluation(profile_name="hard", star_rating=1, failures=[])),
        (scenarios[2], GateEvaluation(profile_name="hard", star_rating=0, failures=["too many expiries"])),
    ]
    evaluation = evaluate_release_suite(
        suite_name="default",
        scenario_evaluations=scenario_evaluations_with_failure,
        min_pass_rate=0.66,
    )
    assert evaluation.passed
    assert evaluation.failures == []
    assert evaluation.scenario_failures == ["rush_hour+tight_hub: too many expiries"]

    all_passing = [
        (scenarios[0], GateEvaluation(profile_name="default", star_rating=2, failures=[])),
        (scenarios[1], GateEvaluation(profile_name="hard", star_rating=1, failures=[])),
        (scenarios[2], GateEvaluation(profile_name="rush", star_rating=1, failures=[])),
    ]
    passing_eval = evaluate_release_suite(
        suite_name="default",
        scenario_evaluations=all_passing,
        min_pass_rate=1.0,
    )
    assert passing_eval.passed

    strict = evaluate_release_suite(
        suite_name="default",
        scenario_evaluations=scenario_evaluations_with_failure,
        min_pass_rate=1.0,
    )
    assert not strict.passed
    assert strict.failures == ["release pass_rate 0.67 < required 1.00"]
    assert strict.scenario_failures == ["rush_hour+tight_hub: too many expiries"]
