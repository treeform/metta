"""Canonical Overcogged game recipe."""

from __future__ import annotations

from collections.abc import Sequence

import metta.games.overcogged.audit as overcogged_audit
import metta.tools as tools
from cogames.games.overcogged.variants import OVERCOOKED_INTERFACE_VARIANTS, OVERCOOKED_MECHANICS
from metta.common.tool import Tool
from metta.games.games import GAMES, make_game
from metta.games.overcogged.tree_curriculum import OvercookedTreeTaskGenerator
from metta.rl.curriculum import env_curriculum
from metta.rl.curriculum.tree_curriculum import make_tree_curriculum
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from metta.sim.simulation_config import SimulationConfig
from metta.tools.overcogged_audit import OvercookedAuditTool, OvercookedBalanceSweepTool
from mettagrid.policy.loader import discover_and_register_policies
from recipes.game.common import (
    build_production_gate_report,
    parse_variants,
    production_gate_check,
    resolve_num_agents,
    write_production_gate_report,
)

DEFAULT_PLAY_NUM_AGENTS = 4
DEFAULT_NUM_AGENTS = 8
DEFAULT_MAX_TRAIN_STEPS = 300
DEFAULT_EVAL_VARIANT_SETS: tuple[tuple[str, ...], ...] = (
    (),
    ("hard", "layout_compact"),
    ("rush_hour", "layout_tight_flow"),
)


def _make_env(
    *,
    num_agents: int,
    max_steps: int,
    variants: Sequence[str] | None,
):
    return make_game(
        "overcogged",
        num_agents=num_agents,
        max_steps=max_steps,
        variants=list(variants) if variants else None,
    )


def _resolve_steps(max_steps: int | None) -> int:
    return DEFAULT_MAX_TRAIN_STEPS if max_steps is None else max_steps


class OvercookedProductionGateTool(Tool):
    policy_uri: str | None = None
    baseline_policy_uri: str = "metta://policy/random"
    release_suite: str = "default"
    release_seeds: str = "7,11,13"
    release_episodes_per_seed: int = 2
    num_agents: int = 1
    max_steps: int | None = None
    release_min_pass_rate: float = 1.0
    output_json: str | None = None
    print_json: bool = True

    def invoke(self, args: dict[str, str]) -> int:
        del args
        info = GAMES["overcogged"]
        resolved_policy_uri = self.policy_uri or info["policy_uri"]
        for package_name in info["policy_packages"]:
            discover_and_register_policies(package_name)

        payload, _ = overcogged_audit._run_release_check(
            policy_uri=resolved_policy_uri,
            baseline_policy_uri=self.baseline_policy_uri,
            suite_name=self.release_suite,
            seeds=overcogged_audit._parse_seeds(self.release_seeds),
            episodes_per_seed=self.release_episodes_per_seed,
            max_steps=_resolve_steps(self.max_steps),
            num_agents=self.num_agents,
            min_pass_rate=self.release_min_pass_rate,
        )
        release_evaluation = payload["release_evaluation"]
        checks = [
            production_gate_check(
                "release_suite",
                passed=bool(payload["passed"]),
                detail="; ".join(str(item) for item in release_evaluation["failures"]) or None,
                value=float(release_evaluation["pass_rate"]),
                min_value=float(release_evaluation["min_pass_rate"]),
            )
        ]
        for scenario_record in payload["scenarios"]:
            gate_evaluation = scenario_record["gate_evaluation"]
            checks.append(
                production_gate_check(
                    f"release_suite.{scenario_record['scenario']['name']}",
                    passed=bool(scenario_record["passed"]),
                    detail="; ".join(str(item) for item in gate_evaluation["failures"]) or None,
                    value=int(gate_evaluation["star_rating"]),
                )
            )

        report = build_production_gate_report(
            "overcogged",
            checks,
            metrics={
                "release_pass_rate": float(release_evaluation["pass_rate"]),
                "release_min_pass_rate": float(release_evaluation["min_pass_rate"]),
                "num_agents": self.num_agents,
                "max_steps": _resolve_steps(self.max_steps),
            },
            artifacts=payload,
        )
        write_production_gate_report(report, output_json=self.output_json, print_json=self.print_json)
        return 0 if report.production_ready else 1


def play(
    policy_uri: str | None = None,
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | None = None,
    autostart: bool = True,
) -> tools.PlayTool:
    info = GAMES["overcogged"]
    if policy_uri is None:
        policy_uri = info["policy_uri"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    effective_num_agents = resolve_num_agents(num_agents=num_agents, cogs=cogs, default=DEFAULT_PLAY_NUM_AGENTS)
    variant_list = parse_variants(variants)
    steps = _resolve_steps(max_steps)
    env = _make_env(
        num_agents=effective_num_agents,
        max_steps=steps,
        variants=variant_list,
    )
    sim = SimulationConfig(suite="overcogged", name="basic", env=env)
    return tools.PlayTool(
        sim=sim,
        policy_uri=policy_uri,
        max_steps=env.game.max_steps,
        autostart=autostart,
    )


def train(
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | None = None,
) -> tools.TrainTool:
    effective_num_agents = resolve_num_agents(num_agents=num_agents, cogs=cogs, default=DEFAULT_NUM_AGENTS)
    steps = _resolve_steps(max_steps)
    variant_list = parse_variants(variants)
    if variant_list:
        env = _make_env(num_agents=effective_num_agents, max_steps=steps, variants=variant_list)
        curriculum = env_curriculum(env.model_copy(deep=True))
    else:
        curriculum = make_tree_curriculum(
            game="overcogged",
            mechanics=OVERCOOKED_MECHANICS,
            num_agents=effective_num_agents,
            max_steps=steps,
            interface_variants=OVERCOOKED_INTERFACE_VARIANTS,
            task_generator_config_cls=OvercookedTreeTaskGenerator.Config,
        )

    variant_sets = (tuple(variant_list),) if variant_list else DEFAULT_EVAL_VARIANT_SETS
    eval_sims = [
        SimulationConfig(
            suite="overcogged",
            name=f"eval_{'+'.join(variant_set) if variant_set else 'basic'}",
            env=_make_env(num_agents=effective_num_agents, max_steps=steps, variants=variant_set),
        )
        for variant_set in variant_sets
    ]
    return tools.TrainTool(
        training_env=TrainingEnvironmentConfig(curriculum=curriculum),
        evaluator=EvaluatorConfig(simulations=eval_sims),
    )


def audit(
    policy_uri: str | None = None,
    variants: Sequence[str] | None = None,
    episodes: int = 3,
    num_agents: int | None = 1,
    cogs: int | None = None,
    max_steps: int | None = None,
    seed: int = 7,
    enforce_gates: bool = False,
    gate_profile: str = "default",
    enforce_mechanics: bool = False,
    mechanics_profile: str = "core",
    min_completion_rate: float = 1.0,
    min_mechanics_score: float = 1.0,
    baseline_policy_uri: str = "metta://policy/random",
    release_check: bool = False,
    release_suite: str = "default",
    release_seeds: str | int = "7,11,13",
    release_episodes_per_seed: int = 2,
    release_min_pass_rate: float = 1.0,
    output_json: str | None = None,
    episodes_jsonl: str | None = None,
    detailed_episode_json: str | None = None,
) -> OvercookedAuditTool:
    effective_num_agents = resolve_num_agents(num_agents=num_agents, cogs=cogs, default=DEFAULT_NUM_AGENTS)
    variant_list = parse_variants(variants)
    steps = _resolve_steps(max_steps)
    return OvercookedAuditTool(
        policy_uri=policy_uri,
        variants=",".join(variant_list) if variant_list else None,
        episodes=episodes,
        max_steps=steps,
        num_agents=effective_num_agents,
        seed=seed,
        enforce_gates=enforce_gates,
        gate_profile=gate_profile,
        enforce_mechanics=enforce_mechanics,
        mechanics_profile=mechanics_profile,
        min_completion_rate=min_completion_rate,
        min_mechanics_score=min_mechanics_score,
        baseline_policy_uri=baseline_policy_uri,
        release_check=release_check,
        release_suite=release_suite,
        release_seeds=str(release_seeds),
        release_episodes_per_seed=release_episodes_per_seed,
        release_min_pass_rate=release_min_pass_rate,
        output_json=output_json,
        episodes_jsonl=episodes_jsonl,
        detailed_episode_json=detailed_episode_json,
    )


def balance_sweep(
    policy_uri: str | None = None,
    baseline_policy_uri: str = "metta://policy/random",
    scenario_suite: str = "default",
    agent_counts: str | int = "1,2,3,4",
    seeds: str | int = "7,11,13",
    episodes_per_seed: int = 2,
    max_steps: int | None = None,
    min_pass_rate: float | None = None,
    enforce_gates: bool = False,
    scale_multi_agent_sps: bool = True,
    require_completion: bool = False,
    recommend_thresholds: bool = False,
    output_json: str | None = None,
) -> OvercookedBalanceSweepTool:
    steps = _resolve_steps(max_steps)
    return OvercookedBalanceSweepTool(
        policy_uri=policy_uri,
        baseline_policy_uri=baseline_policy_uri,
        scenario_suite=scenario_suite,
        agent_counts=str(agent_counts),
        seeds=str(seeds),
        episodes_per_seed=episodes_per_seed,
        max_steps=steps,
        min_pass_rate=min_pass_rate,
        enforce_gates=enforce_gates,
        scale_multi_agent_sps=scale_multi_agent_sps,
        require_completion=require_completion,
        recommend_thresholds=recommend_thresholds,
        output_json=output_json,
    )


def production_gate(
    policy_uri: str | None = None,
    baseline_policy_uri: str = "metta://policy/random",
    release_suite: str = "default",
    release_seeds: str | int = "7,11,13",
    release_episodes_per_seed: int = 2,
    num_agents: int = 1,
    max_steps: int | None = None,
    release_min_pass_rate: float = 1.0,
    output_json: str | None = None,
    print_json: bool = True,
) -> OvercookedProductionGateTool:
    return OvercookedProductionGateTool(
        policy_uri=policy_uri,
        baseline_policy_uri=baseline_policy_uri,
        release_suite=release_suite,
        release_seeds=str(release_seeds),
        release_episodes_per_seed=release_episodes_per_seed,
        num_agents=num_agents,
        max_steps=max_steps,
        release_min_pass_rate=release_min_pass_rate,
        output_json=output_json,
        print_json=print_json,
    )
