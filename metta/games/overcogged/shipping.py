"""Shipping-quality gates for Overcogged headless audits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from metta.games.overcogged.content_lock import LAUNCH_CONTENT_PROFILE_V1


class AuditSummaryLike(Protocol):
    avg_reward_sum: float
    avg_orders_arrived: float
    avg_orders_served: float
    avg_orders_expired: float
    avg_steps_per_s: float


@dataclass(frozen=True, slots=True)
class ShippingGateProfile:
    name: str
    min_avg_reward_sum: float
    min_avg_orders_served: float
    max_avg_orders_expired: float
    min_orders_served_delta_vs_random: float
    min_avg_steps_per_s: float
    min_star_rating: int


@dataclass(frozen=True, slots=True)
class GateEvaluation:
    profile_name: str
    star_rating: int
    failures: list[str]

    @property
    def passed(self) -> bool:
        return not self.failures


@dataclass(frozen=True, slots=True)
class ReleaseScenario:
    name: str
    variants: tuple[str, ...]
    profile_name: str


@dataclass(frozen=True, slots=True)
class ReleaseGateEvaluation:
    suite_name: str
    pass_rate: float
    min_pass_rate: float
    scenario_evaluations: list[tuple[ReleaseScenario, GateEvaluation]]
    scenario_failures: list[str]
    failures: list[str]

    @property
    def passed(self) -> bool:
        return not self.failures


SHIPPING_GATE_PROFILES: dict[str, ShippingGateProfile] = {
    "default": ShippingGateProfile(
        name="default",
        min_avg_reward_sum=2.5,
        min_avg_orders_served=3.0,
        max_avg_orders_expired=4.5,
        min_orders_served_delta_vs_random=2.0,
        min_avg_steps_per_s=600.0,
        min_star_rating=2,
    ),
    "hard": ShippingGateProfile(
        name="hard",
        min_avg_reward_sum=0.5,
        min_avg_orders_served=0.8,
        max_avg_orders_expired=9.0,
        min_orders_served_delta_vs_random=0.8,
        min_avg_steps_per_s=600.0,
        min_star_rating=1,
    ),
    "rush": ShippingGateProfile(
        name="rush",
        min_avg_reward_sum=0.5,
        min_avg_orders_served=1.0,
        max_avg_orders_expired=10.0,
        min_orders_served_delta_vs_random=1.0,
        min_avg_steps_per_s=600.0,
        min_star_rating=1,
    ),
}

RELEASE_SCENARIO_SUITES: dict[str, tuple[ReleaseScenario, ...]] = {
    "default": (
        ReleaseScenario(name="default", variants=(), profile_name="default"),
        ReleaseScenario(name="hard+tight_hub", variants=("hard", "tight_hub"), profile_name="hard"),
        ReleaseScenario(name="rush_hour+tight_hub", variants=("rush_hour", "tight_hub"), profile_name="rush"),
    ),
}


def get_shipping_gate_profile(name: str = "default") -> ShippingGateProfile:
    if name not in SHIPPING_GATE_PROFILES:
        available = ", ".join(sorted(SHIPPING_GATE_PROFILES))
        raise ValueError(f"Unknown shipping gate profile {name!r}. Available: {available}")
    return SHIPPING_GATE_PROFILES[name]


def get_release_scenarios(suite_name: str = "default") -> tuple[ReleaseScenario, ...]:
    if suite_name not in RELEASE_SCENARIO_SUITES:
        available = ", ".join(sorted(RELEASE_SCENARIO_SUITES))
        raise ValueError(f"Unknown release scenario suite {suite_name!r}. Available: {available}")
    return RELEASE_SCENARIO_SUITES[suite_name]


def compute_star_rating(summary: AuditSummaryLike) -> int:
    arrived = max(summary.avg_orders_arrived, 1.0)
    served_ratio = summary.avg_orders_served / arrived
    expiry_ratio = summary.avg_orders_expired / arrived

    if summary.avg_orders_served >= 8.0 and served_ratio >= 0.45 and expiry_ratio <= 0.45:
        return 3
    if summary.avg_orders_served >= 3.0 and served_ratio >= 0.15 and expiry_ratio <= 0.75:
        return 2
    if summary.avg_orders_served >= 1.0 and expiry_ratio <= 0.9:
        return 1
    return 0


def compute_medal_name(summary: AuditSummaryLike) -> str:
    stars = compute_star_rating(summary)
    medal = "none"
    for tier in LAUNCH_CONTENT_PROFILE_V1.scoring_tiers:
        if stars >= tier.min_stars:
            medal = tier.name
    return medal


def evaluate_shipping_gates(
    *,
    scripted: AuditSummaryLike,
    random_baseline: AuditSummaryLike,
    profile: ShippingGateProfile,
) -> GateEvaluation:
    failures: list[str] = []
    star_rating = compute_star_rating(scripted)
    served_delta = scripted.avg_orders_served - random_baseline.avg_orders_served

    if scripted.avg_reward_sum < profile.min_avg_reward_sum:
        failures.append(f"avg_reward_sum {scripted.avg_reward_sum:.2f} < required {profile.min_avg_reward_sum:.2f}")
    if scripted.avg_orders_served < profile.min_avg_orders_served:
        failures.append(
            f"avg_orders_served {scripted.avg_orders_served:.2f} < required {profile.min_avg_orders_served:.2f}"
        )
    if scripted.avg_orders_expired > profile.max_avg_orders_expired:
        failures.append(
            f"avg_orders_expired {scripted.avg_orders_expired:.2f} > allowed {profile.max_avg_orders_expired:.2f}"
        )
    if served_delta < profile.min_orders_served_delta_vs_random:
        failures.append(
            "orders_served delta vs random "
            f"{served_delta:.2f} < required {profile.min_orders_served_delta_vs_random:.2f}"
        )
    if scripted.avg_steps_per_s < profile.min_avg_steps_per_s:
        failures.append(f"avg_steps_per_s {scripted.avg_steps_per_s:.1f} < required {profile.min_avg_steps_per_s:.1f}")
    if star_rating < profile.min_star_rating:
        failures.append(f"star_rating {star_rating} < required {profile.min_star_rating}")

    return GateEvaluation(profile_name=profile.name, star_rating=star_rating, failures=failures)


def evaluate_release_suite(
    *,
    suite_name: str,
    scenario_evaluations: list[tuple[ReleaseScenario, GateEvaluation]],
    min_pass_rate: float,
) -> ReleaseGateEvaluation:
    if not 0.0 <= min_pass_rate <= 1.0:
        raise ValueError("min_pass_rate must be in [0, 1]")

    if not scenario_evaluations:
        raise ValueError("scenario_evaluations must not be empty")

    total = len(scenario_evaluations)
    passed = sum(1 for _, evaluation in scenario_evaluations if evaluation.passed)
    pass_rate = passed / total

    failures: list[str] = []
    scenario_failures: list[str] = []
    if pass_rate < min_pass_rate:
        failures.append(f"release pass_rate {pass_rate:.2f} < required {min_pass_rate:.2f}")
    for scenario, evaluation in scenario_evaluations:
        if evaluation.passed:
            continue
        for failure in evaluation.failures:
            scenario_failures.append(f"{scenario.name}: {failure}")

    return ReleaseGateEvaluation(
        suite_name=suite_name,
        pass_rate=pass_rate,
        min_pass_rate=min_pass_rate,
        scenario_evaluations=scenario_evaluations,
        scenario_failures=scenario_failures,
        failures=failures,
    )
