"""Unit tests for Overcooked balance sweep helpers."""

from metta.games.overcooked.balance_sweep import (
    _effective_gate_profile,
    _recommend_thresholds,
    _resolve_min_pass_rate,
)
from metta.games.overcooked.shipping import ShippingGateProfile


def test_recommend_thresholds_returns_per_scenario_values() -> None:
    records = [
        {
            "scenario": {"name": "default"},
            "scripted_summary": {
                "avg_reward_sum": 3.0,
                "avg_orders_served": 3.0,
                "avg_orders_expired": 4.0,
                "avg_steps_per_s": 3000.0,
            },
        },
        {
            "scenario": {"name": "default"},
            "scripted_summary": {
                "avg_reward_sum": 2.0,
                "avg_orders_served": 2.0,
                "avg_orders_expired": 5.0,
                "avg_steps_per_s": 2000.0,
            },
        },
        {
            "scenario": {"name": "hard+tight_hub"},
            "scripted_summary": {
                "avg_reward_sum": 1.0,
                "avg_orders_served": 2.0,
                "avg_orders_expired": 6.0,
                "avg_steps_per_s": 1500.0,
            },
        },
    ]
    recommendations = _recommend_thresholds(records)
    assert set(recommendations) == {"default", "hard+tight_hub"}
    assert recommendations["default"]["min_avg_reward_sum"] == 1.8
    assert recommendations["default"]["max_avg_orders_expired"] == 5.5
    assert recommendations["hard+tight_hub"]["min_avg_steps_per_s"] == 1200.0


def test_resolve_min_pass_rate_defaults_by_mode() -> None:
    assert _resolve_min_pass_rate(raw=None, enforce_gates=False) == 0.0
    assert _resolve_min_pass_rate(raw=None, enforce_gates=True) == 1.0


def test_resolve_min_pass_rate_honors_explicit_value() -> None:
    assert _resolve_min_pass_rate(raw=0.8, enforce_gates=False) == 0.8
    assert _resolve_min_pass_rate(raw=0.8, enforce_gates=True) == 0.8


def test_effective_gate_profile_scales_sps_for_multi_agent() -> None:
    profile = ShippingGateProfile(
        name="test",
        min_avg_reward_sum=1.0,
        min_avg_orders_served=1.0,
        max_avg_orders_expired=5.0,
        min_orders_served_delta_vs_random=0.5,
        min_avg_steps_per_s=600.0,
        min_star_rating=1,
    )
    effective = _effective_gate_profile(profile=profile, agent_count=4, scale_multi_agent_sps=True)
    assert effective.min_avg_steps_per_s == 150.0


def test_effective_gate_profile_can_disable_multi_agent_scaling() -> None:
    profile = ShippingGateProfile(
        name="test",
        min_avg_reward_sum=1.0,
        min_avg_orders_served=1.0,
        max_avg_orders_expired=5.0,
        min_orders_served_delta_vs_random=0.5,
        min_avg_steps_per_s=600.0,
        min_star_rating=1,
    )
    effective = _effective_gate_profile(profile=profile, agent_count=4, scale_multi_agent_sps=False)
    assert effective.min_avg_steps_per_s == 600.0
