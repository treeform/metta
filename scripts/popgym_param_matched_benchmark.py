#!/usr/bin/env -S uv run

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

from cortex.fabric import FabricFamilyConfig
from pydantic import BaseModel, ConfigDict

from metta.agent.policies.fabric import FabricPolicyConfig
from metta.perf.popgym_param_match import (
    PolicyParamCounts,
    count_policy_architecture_params,
    find_param_matched_popgym_baseline,
)
from metta.perf.training_harness import compute_training_statistics, configure_for_benchmark, load_artifact
from metta.rl.external import inspect_external_env
from recipes.external import popgym


class PolicyBenchmarkSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    run_name: str
    artifact_path: str
    total_params: int
    trainable_params: int
    sps_mean: float
    sps_median: float
    sps_p10: float
    sps_p90: float
    sps_std: float
    epochs: int
    stability: str
    architecture: dict[str, Any]


class MatchedPopgymBenchmarkSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    env_id: str
    total_timesteps: int
    warmup_epochs: int
    fabric: PolicyBenchmarkSummary
    matched_baseline: PolicyBenchmarkSummary
    sps_ratio_fabric_vs_baseline: float
    sps_delta_pct_fabric_vs_baseline: float
    param_ratio_fabric_vs_baseline: float


def _parse_family_mix(spec: str) -> tuple[dict[str, FabricFamilyConfig], dict[str, float]]:
    families: dict[str, FabricFamilyConfig] = {}
    mix: dict[str, float] = {}
    for item in spec.split(","):
        entry = item.strip()
        if not entry:
            continue
        family_name, weight_str = entry.split("=", 1)
        family_key = family_name.strip()
        if family_key not in ("slstm", "axoncell"):
            raise ValueError(f"Unsupported fabric family '{family_key}' in --fabric-family-mix")
        weight = float(weight_str.strip())
        if weight <= 0.0:
            raise ValueError("--fabric-family-mix weights must be positive")
        families[family_key] = FabricFamilyConfig(family_type=family_key)
        mix[family_key] = weight
    if not families:
        raise ValueError("--fabric-family-mix must include at least one family")
    return families, mix


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark fabric against a parameter-matched POPGym baseline.")
    parser.add_argument("--env-id", default="popgym-VelocityOnlyCartpoleEasy-v0")
    parser.add_argument("--total-timesteps", type=int, default=819_200)
    parser.add_argument("--warmup-epochs", type=int, default=1)
    parser.add_argument(
        "--baseline-kind",
        choices=("default_stack", "semantic_multiscale"),
        default="semantic_multiscale",
        help="Use semantic_multiscale for PR-facing comparisons; keep default_stack for smaller debug baselines.",
    )
    parser.add_argument("--baseline-layer-options", default="2,3,4")
    parser.add_argument(
        "--baseline-output-dims",
        default="8,16,24,32,40,48,56,64,72,80,88,96,104,112,120,128,136,144,152,160,168,176,184,192,200,208,216,224,232,240,248,256",
    )
    parser.add_argument("--baseline-actor-multipliers", default="1,2,4")
    parser.add_argument("--baseline-critic-multipliers", default="2,4,8")
    parser.add_argument("--fabric-default-k", type=int, default=None)
    parser.add_argument("--fabric-family-mix", default="slstm=0.5,axoncell=0.5")
    parser.add_argument("--fabric-use-family-streams", action="store_true")
    parser.add_argument("--run", default=None)
    parser.add_argument("--output", default=None, help="Summary JSON path.")
    parser.add_argument("--print-per-epoch", action="store_true")
    return parser.parse_args()


def _policy_summary(
    *,
    label: str,
    run_name: str,
    artifact_path: Path,
    params: PolicyParamCounts,
    architecture: Any,
) -> PolicyBenchmarkSummary:
    artifact = load_artifact(artifact_path)
    stats = compute_training_statistics(artifact)
    return PolicyBenchmarkSummary(
        label=label,
        run_name=run_name,
        artifact_path=str(artifact_path),
        total_params=params.total,
        trainable_params=params.trainable,
        sps_mean=stats.sps_mean,
        sps_median=stats.sps_median,
        sps_p10=stats.sps_p10,
        sps_p90=stats.sps_p90,
        sps_std=stats.sps_std,
        epochs=stats.epochs,
        stability=stats.stability,
        architecture=architecture.model_dump(mode="json"),
    )


def _run_policy_benchmark(
    *,
    env_id: str,
    label: str,
    run_name: str,
    total_timesteps: int,
    warmup_epochs: int,
    print_per_epoch: bool,
    architecture: Any,
    params: PolicyParamCounts,
) -> PolicyBenchmarkSummary:
    tool = popgym.train(env_id=env_id, policy_architecture=architecture.model_copy(deep=True))
    tool.trainer.total_timesteps = total_timesteps
    artifact_path = Path(tool.system.data_dir) / run_name / "microbench.json"
    configure_for_benchmark(
        tool,
        run_name=run_name,
        output_path=artifact_path,
        warmup_epochs=warmup_epochs,
        print_per_epoch=print_per_epoch,
        run_metadata={
            "run": run_name,
            "env_id": env_id,
            "policy_label": label,
            "policy_total_params": params.total,
            "policy_trainable_params": params.trainable,
        },
    )
    tool.apply_defaults_and_mutations({"run": run_name})
    config_snapshot_path = artifact_path.with_name("microbench_config.json")
    config_snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    config_snapshot_path.write_text(json.dumps(tool.model_dump(mode="json"), indent=2, sort_keys=True) + "\n")
    exit_code = tool.invoke({"run": run_name}) or 0
    if exit_code != 0:
        raise SystemExit(exit_code)
    return _policy_summary(
        label=label,
        run_name=run_name,
        artifact_path=artifact_path,
        params=params,
        architecture=architecture,
    )


def main() -> int:
    args = _parse_args()
    timestamp = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_prefix = args.run or f"popgym-param-match-{timestamp}"
    baseline_layer_options = tuple(int(layer) for layer in args.baseline_layer_options.split(",") if layer.strip())
    baseline_output_dims = tuple(int(dim) for dim in args.baseline_output_dims.split(",") if dim.strip())
    baseline_actor_multipliers = tuple(
        int(value) for value in args.baseline_actor_multipliers.split(",") if value.strip()
    )
    baseline_critic_multipliers = tuple(
        int(value) for value in args.baseline_critic_multipliers.split(",") if value.strip()
    )
    if not baseline_layer_options:
        raise ValueError("--baseline-layer-options must include at least one layer count")
    if not baseline_output_dims:
        raise ValueError("--baseline-output-dims must include at least one output dim")
    if not baseline_actor_multipliers:
        raise ValueError("--baseline-actor-multipliers must include at least one multiplier")
    if not baseline_critic_multipliers:
        raise ValueError("--baseline-critic-multipliers must include at least one multiplier")

    env_probe_tool = popgym.train(env_id=args.env_id)
    env_info = inspect_external_env(env_probe_tool.training_env.external)
    fabric_architecture = FabricPolicyConfig()
    fabric_update: dict[str, Any] = {}
    if args.fabric_default_k is not None:
        fabric_update["default_k"] = args.fabric_default_k
        fabric_update["k_max"] = max(int(fabric_architecture.fabric.k_max), int(args.fabric_default_k))
    if args.fabric_family_mix:
        families, cell_mix = _parse_family_mix(args.fabric_family_mix)
        fabric_update["families"] = families
        fabric_update["cell_mix"] = cell_mix
    if args.fabric_use_family_streams:
        fabric_update["use_family_cuda_streams"] = True
    if fabric_update:
        fabric_architecture = fabric_architecture.model_copy(
            update={"fabric": fabric_architecture.fabric.model_copy(update=fabric_update)}
        )
    fabric_params = count_policy_architecture_params(env_info.policy_env_info, fabric_architecture)
    baseline_match = find_param_matched_popgym_baseline(
        env_info.policy_env_info,
        target_total_params=fabric_params.total,
        baseline_kind=args.baseline_kind,
        num_inner_steps=int(fabric_architecture.fabric.default_k),
        output_dims=baseline_output_dims,
        num_layers_options=baseline_layer_options,
        actor_multipliers=baseline_actor_multipliers,
        critic_multipliers=baseline_critic_multipliers,
    )

    print(
        {
            "env_id": args.env_id,
            "fabric_params": fabric_params.model_dump(),
            "matched_baseline": {
                "baseline_kind": baseline_match.baseline_kind,
                "output_dim": baseline_match.output_dim,
                "actor_hidden": baseline_match.actor_hidden,
                "critic_hidden": baseline_match.critic_hidden,
                "num_layers": baseline_match.num_layers,
                "num_inner_steps": baseline_match.num_inner_steps,
                **baseline_match.params.model_dump(),
            },
        },
        flush=True,
    )

    baseline_summary = _run_policy_benchmark(
        env_id=args.env_id,
        label="matched_baseline",
        run_name=f"{run_prefix}.baseline",
        total_timesteps=args.total_timesteps,
        warmup_epochs=args.warmup_epochs,
        print_per_epoch=args.print_per_epoch,
        architecture=baseline_match.architecture,
        params=baseline_match.params,
    )
    fabric_summary = _run_policy_benchmark(
        env_id=args.env_id,
        label="fabric",
        run_name=f"{run_prefix}.fabric",
        total_timesteps=args.total_timesteps,
        warmup_epochs=args.warmup_epochs,
        print_per_epoch=args.print_per_epoch,
        architecture=fabric_architecture,
        params=fabric_params,
    )

    summary = MatchedPopgymBenchmarkSummary(
        env_id=args.env_id,
        total_timesteps=args.total_timesteps,
        warmup_epochs=args.warmup_epochs,
        fabric=fabric_summary,
        matched_baseline=baseline_summary,
        sps_ratio_fabric_vs_baseline=fabric_summary.sps_mean / baseline_summary.sps_mean,
        sps_delta_pct_fabric_vs_baseline=((fabric_summary.sps_mean / baseline_summary.sps_mean) - 1.0) * 100.0,
        param_ratio_fabric_vs_baseline=fabric_summary.total_params / baseline_summary.total_params,
    )

    print(summary.model_dump_json(indent=2), flush=True)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(summary.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
