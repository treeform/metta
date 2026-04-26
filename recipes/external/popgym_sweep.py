#!/usr/bin/env -S uv run
# ruff: noqa: E402

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from typing import Literal, Optional

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
_REPO_ROOT = str(Path(__file__).resolve().parents[2])
_POPGYM_SRC = str(Path(__file__).resolve().parents[2] / "external-envs" / "popgym" / "src")
if sys.path and sys.path[0] == _SCRIPT_DIR:
    sys.path.pop(0)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
if _POPGYM_SRC not in sys.path:
    sys.path.insert(0, _POPGYM_SRC)

import numpy as np
import torch
import wandb
from external_envs.popgym import list_popgym_env_ids, unsupported_reason_for_popgym_env
from tensordict import TensorDict

from metta.agent.policy import Policy
from metta.agent.utils import ensure_sequence_metadata
from metta.common.wandb.context import WandbConfig, WandbContext, WandbRun
from metta.rl.checkpoint_manager import CheckpointManager
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env, make_external_env
from metta.tools.utils.auto_config import auto_run_name, auto_wandb_config
from mettagrid.base_config import Config
from mettagrid.policy.loader import initialize_or_load_policy
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri
from recipes.external import popgym


class PopgymSweepResult(Config):
    status: Literal["ok", "unsupported", "failed"]
    env_id: str
    policy_architecture: Optional[str] = None
    run_name: Optional[str] = None
    policy_uri: Optional[str] = None
    reason: Optional[str] = None
    log_path: Optional[str] = None
    returncode: Optional[int] = None
    episodes: Optional[int] = None
    target_epochs: Optional[int] = None
    target_timesteps: Optional[int] = None
    batch_size: Optional[int] = None
    minibatch_size: Optional[int] = None
    bptt_horizon: Optional[int] = None
    update_epochs: Optional[int] = None
    async_factor: Optional[int] = None
    forward_pass_minibatch_target_size: Optional[int] = None
    train_wall_sec: Optional[float] = None
    train_wall_sps: Optional[float] = None
    max_episode_steps: Optional[int] = None
    trained_return_mean: Optional[float] = None
    trained_return_std: Optional[float] = None
    trained_length_mean: Optional[float] = None
    trained_length_std: Optional[float] = None
    random_return_mean: Optional[float] = None
    random_return_std: Optional[float] = None
    random_length_mean: Optional[float] = None
    random_length_std: Optional[float] = None
    return_delta: Optional[float] = None
    length_delta: Optional[float] = None


class PopgymSweepSummary(Config):
    total_envs: int
    ok_envs: int
    unsupported_envs: int
    failed_envs: int
    total_train_wall_sec: float
    mean_train_wall_sec: float
    mean_train_wall_sps: float
    mean_return_delta: float
    mean_length_delta: float
    positive_return_delta_envs: int
    negative_return_delta_envs: int
    flat_return_delta_envs: int
    positive_length_delta_envs: int
    negative_length_delta_envs: int
    flat_length_delta_envs: int
    family_mean_return_delta: dict[str, float]
    family_mean_length_delta: dict[str, float]
    difficulty_mean_return_delta: dict[str, float]
    difficulty_mean_length_delta: dict[str, float]
    top_return_delta_envs: dict[str, float]
    bottom_return_delta_envs: dict[str, float]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train and evaluate PPO on all supported POPGym envs.")
    parser.add_argument("--env-id", default=None, help="Run a single env instead of the full POPGym registry.")
    parser.add_argument("--run", default=None, help="Sweep run name (default: local.popgym_sweep.<user>.<ts>).")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory for sweep artifacts (default: train_dir/<run>).",
    )
    parser.add_argument("--output", default=None, help="Single-env JSON output path.")
    parser.add_argument("--episodes", type=int, default=16, help="Evaluation episodes per env.")
    parser.add_argument("--seed-base", type=int, default=10_000, help="Base seed for evaluation episodes.")
    parser.add_argument("--min-epochs", type=int, default=50, help="Minimum trainer epochs per env.")
    parser.add_argument(
        "--total-timesteps",
        type=int,
        default=popgym.PPO_TOTAL_TIMESTEPS,
        help="Requested training timesteps per env before rounding up to a full rollout.",
    )
    parser.add_argument("--device", default="cuda", help="Training device for per-env runs.")
    parser.add_argument(
        "--policy-architecture",
        default=None,
        help="Optional policy architecture short name or config path passed to recipes.external.popgym.train.",
    )
    parser.add_argument(
        "--env-slice-count",
        type=int,
        default=1,
        help="Split the sorted POPGym env list into N round-robin slices and run only one slice.",
    )
    parser.add_argument(
        "--env-slice-index",
        type=int,
        default=0,
        help="0-based round-robin slice index to run when --env-slice-count > 1.",
    )
    parser.add_argument(
        "--recipe-module",
        default="recipes.external.popgym",
        help="Recipe module providing train(**kwargs) for each POPGym env.",
    )
    parser.add_argument(
        "--launcher",
        choices=("inline", "run_sh"),
        default="inline",
        help="How to launch each per-env training job.",
    )
    parser.add_argument("--num-gpus", type=int, default=8, help="GPUs to use per-env when launcher=run_sh.")
    parser.add_argument(
        "--master-port-base",
        type=int,
        default=12600,
        help="Base MASTER_PORT for sequential per-env run.sh launches.",
    )
    parser.add_argument(
        "--wandb",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Log the aggregate sweep results to W&B.",
    )
    parser.add_argument(
        "--train-wandb",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Also allow each per-env training run to create its own W&B run under the sweep group.",
    )
    args = parser.parse_args()
    if args.env_slice_count <= 0:
        parser.error("--env-slice-count must be >= 1")
    if not (0 <= args.env_slice_index < args.env_slice_count):
        parser.error("--env-slice-index must satisfy 0 <= index < count")
    return args


def _load_recipe_module(recipe_module: str):
    module = importlib.import_module(recipe_module)
    if not hasattr(module, "train"):
        raise AttributeError(f"{recipe_module} must define train(**kwargs)")
    return module


def _recipe_accepts_policy_architecture(recipe_module) -> bool:
    return "policy_architecture" in inspect.signature(recipe_module.train).parameters


def _recipe_kwargs_for_env(env_id: str) -> dict[str, object]:
    kwargs: dict[str, object] = {"env_id": env_id}
    if env_id.startswith("popgym-Battleship"):
        kwargs["previous_action"] = True
        kwargs["discrete_action"] = True
    if env_id.startswith("popgym-CountRecall"):
        kwargs["count_recall_fix_action_space"] = True
        kwargs["count_recall_error_clamp"] = 4.0
    if env_id.startswith("popgym-MineSweeper"):
        kwargs["discrete_action"] = True
    return kwargs


def _run_name_for_env(sweep_run: str, env_id: str) -> str:
    env_suffix = env_id.removeprefix("popgym-").removesuffix("-v0").replace("-", "_")
    return f"{sweep_run}.{env_suffix}"


def _sanitize_env_id(env_id: str) -> str:
    return env_id.replace("/", "_").replace(":", "_")


def _env_family(env_id: str) -> str:
    family = env_id.removeprefix("popgym-").removesuffix("-v0")
    for suffix in ("Easy", "Medium", "Hard"):
        if family.endswith(suffix):
            return family[: -len(suffix)]
    return family


def _env_difficulty(env_id: str) -> str:
    family = env_id.removeprefix("popgym-").removesuffix("-v0")
    for suffix in ("Easy", "Medium", "Hard"):
        if family.endswith(suffix):
            return suffix
    return "Unknown"


def _list_popgym_env_ids() -> list[str]:
    return sorted(list_popgym_env_ids())


def _unsupported_reason(env_id: str) -> Optional[str]:
    return unsupported_reason_for_popgym_env(env_id)


def _select_env_ids(env_ids: list[str], *, env_slice_count: int, env_slice_index: int) -> list[str]:
    if env_slice_count == 1:
        return env_ids
    return [env_id for idx, env_id in enumerate(env_ids) if idx % env_slice_count == env_slice_index]


def _append_jsonl(path: Path, payload: Config) -> None:
    with path.open("a") as handle:
        handle.write(payload.model_dump_json() + "\n")


def _checkpoint_epoch(path: Path) -> int:
    suffix = path.name.rsplit(":v", maxsplit=1)[-1]
    return int(suffix)


def _latest_checkpoint_uri(run_name: str, checkpoint_dir: Path) -> str:
    checkpoint_paths = sorted(checkpoint_dir.glob(f"{run_name}:v*"), key=_checkpoint_epoch)
    assert checkpoint_paths, f"no checkpoint bundles found in {checkpoint_dir}"
    return checkpoint_paths[-1].resolve().as_uri()


def _compute_actions(
    policy: Policy,
    *,
    observations: np.ndarray,
    dones: np.ndarray,
    truncateds: np.ndarray,
    t_in_row: int,
) -> np.ndarray:
    batch_size = int(observations.shape[0])
    device = policy.device
    td = TensorDict(
        {
            "env_obs": torch.as_tensor(observations, device=device),
            "dones": torch.as_tensor(dones, dtype=torch.float32, device=device),
            "truncateds": torch.as_tensor(truncateds, dtype=torch.float32, device=device),
            "agent_slot_ids": torch.arange(batch_size, dtype=torch.long, device=device).unsqueeze(1),
            "row_id": torch.arange(batch_size, dtype=torch.long, device=device),
            "t_in_row": torch.full((batch_size,), t_in_row, dtype=torch.long, device=device),
        },
        batch_size=[batch_size],
    )
    ensure_sequence_metadata(td, batch_size=batch_size, time_steps=1)
    with torch.no_grad():
        policy.forward(td)
    return td["actions"].detach().to(device="cpu", dtype=torch.long).numpy()


def _run_policy_episode(
    policy: Policy,
    *,
    env_config: ExternalEnvironmentConfig,
    seed: int,
) -> tuple[float, int]:
    with closing(make_external_env(env_config)) as env:
        policy.reset()
        policy.reset_memory()

        if env_config.api == "native_puffer":
            observations, _infos = env.reset(seed=seed)
            dones = np.zeros(1, dtype=np.float32)
            truncateds = np.zeros(1, dtype=np.float32)
            episode_return = 0.0
            episode_length = 0

            while not (bool(dones[0]) or bool(truncateds[0])):
                action = _compute_actions(
                    policy,
                    observations=observations,
                    dones=dones,
                    truncateds=truncateds,
                    t_in_row=episode_length,
                )
                observations, rewards, terminals, truncations, _infos = env.step(action)
                episode_return += float(rewards[0])
                episode_length += 1
                dones = terminals.astype(np.float32, copy=False)
                truncateds = truncations.astype(np.float32, copy=False)

            return episode_return, episode_length

        observation, _info = env.reset(seed=seed)
        done = False
        truncated = False
        episode_return = 0.0
        episode_length = 0

        while not (done or truncated):
            action = int(
                _compute_actions(
                    policy,
                    observations=np.expand_dims(observation, axis=0),
                    dones=np.asarray([done], dtype=np.float32),
                    truncateds=np.asarray([truncated], dtype=np.float32),
                    t_in_row=episode_length,
                )[0]
            )
            observation, reward, done, truncated, _info = env.step(action)
            episode_return += float(reward)
            episode_length += 1
        return episode_return, episode_length


def _run_random_episode(
    *,
    env_config: ExternalEnvironmentConfig,
    seed: int,
) -> tuple[float, int]:
    with closing(make_external_env(env_config)) as env:
        if env_config.api == "native_puffer":
            _observations, _infos = env.reset(seed=seed)
            dones = np.zeros(1, dtype=np.float32)
            truncateds = np.zeros(1, dtype=np.float32)
            episode_return = 0.0
            episode_length = 0

            while not (bool(dones[0]) or bool(truncateds[0])):
                sampled = np.asarray(env.single_action_space.sample(), dtype=np.int64)
                action = sampled.reshape(1) if sampled.ndim == 0 else sampled[None, ...]
                _observations, rewards, terminals, truncations, _infos = env.step(action)
                episode_return += float(rewards[0])
                episode_length += 1
                dones = terminals.astype(np.float32, copy=False)
                truncateds = truncations.astype(np.float32, copy=False)

            return episode_return, episode_length

        _observation, _info = env.reset(seed=seed)
        done = False
        truncated = False
        episode_return = 0.0
        episode_length = 0

        while not (done or truncated):
            action = env.action_space.sample()
            _observation, reward, done, truncated, _info = env.step(action)
            episode_return += float(reward)
            episode_length += 1

        return episode_return, episode_length


def _summarize(values: list[float | int]) -> tuple[float, float]:
    array = np.asarray(values, dtype=np.float64)
    return float(array.mean()), float(array.std())


def _resolve_rollout_budget(
    *,
    requested_total_timesteps: int,
    min_epochs: int,
    batch_size: int,
    update_epochs: int,
) -> tuple[int, int]:
    rollout_count = max(
        math.ceil(min_epochs / update_epochs),
        math.ceil(requested_total_timesteps / batch_size),
    )
    return rollout_count * update_epochs, batch_size * rollout_count


def _make_sweep_wandb_config(run: str, output_dir: Path, *, enabled: bool) -> WandbConfig:
    if not enabled:
        return WandbConfig.Off()
    cfg = auto_wandb_config(run, group=run, tags=["popgym", "sweep", "aggregate"])
    cfg.job_type = "popgym_sweep"
    cfg.data_dir = str(output_dir)
    return cfg


def _make_train_wandb_config(sweep_run: str, run_name: str, env_id: str, *, enabled: bool) -> WandbConfig:
    if not enabled:
        return WandbConfig.Off()
    tags = ["popgym", "train", _env_family(env_id), _env_difficulty(env_id)]
    cfg = auto_wandb_config(run_name, group=sweep_run, tags=tags)
    cfg.job_type = "popgym_train"
    return cfg


def _save_sweep_artifacts_to_wandb(output_dir: Path, wandb_run: WandbRun) -> None:
    del wandb_run
    resolved_dir = output_dir.resolve()
    wandb.save(str((resolved_dir / "results.jsonl").resolve()), base_path=str(resolved_dir), policy="live")
    wandb.save(str((resolved_dir / "summary.json").resolve()), base_path=str(resolved_dir), policy="live")
    wandb.save(str((resolved_dir / "config.json").resolve()), base_path=str(resolved_dir), policy="live")
    wandb.save(str((resolved_dir / "per_env" / "*.json").resolve()), base_path=str(resolved_dir), policy="live")


def _wandb_payload_for_result(
    result: PopgymSweepResult,
    *,
    completed: int,
    total: int,
    counts: Counter[str],
) -> dict[str, float]:
    payload: dict[str, float] = {
        "metric/env_index": float(completed),
        "metric/env_total": float(total),
        "sweep/completed_envs": float(completed),
        "sweep/ok_envs": float(counts["ok"]),
        "sweep/unsupported_envs": float(counts["unsupported"]),
        "sweep/failed_envs": float(counts["failed"]),
    }
    if result.status == "ok":
        payload["sweep/train_wall_sec"] = float(result.train_wall_sec)
        payload["sweep/train_wall_sps"] = float(result.train_wall_sps)
        payload["sweep/return_delta"] = float(result.return_delta)
        payload["sweep/length_delta"] = float(result.length_delta)
    return payload


def _update_wandb_summary_for_result(wandb_run: WandbRun, result: PopgymSweepResult) -> None:
    env_prefix = f"env/{_sanitize_env_id(result.env_id)}"
    wandb_run.summary[f"{env_prefix}/status"] = result.status
    if result.status == "unsupported":
        wandb_run.summary[f"{env_prefix}/reason"] = result.reason
        return
    if result.status == "failed":
        wandb_run.summary[f"{env_prefix}/returncode"] = result.returncode
        wandb_run.summary[f"{env_prefix}/log_path"] = result.log_path
        return
    wandb_run.summary[f"{env_prefix}/run_name"] = result.run_name
    wandb_run.summary[f"{env_prefix}/return_delta"] = result.return_delta
    wandb_run.summary[f"{env_prefix}/length_delta"] = result.length_delta
    wandb_run.summary[f"{env_prefix}/train_wall_sec"] = result.train_wall_sec
    wandb_run.summary[f"{env_prefix}/train_wall_sps"] = result.train_wall_sps


def _update_wandb_summary_for_mapping(wandb_run: WandbRun, prefix: str, values: dict[str, object]) -> None:
    for key, value in values.items():
        if isinstance(value, dict):
            _update_wandb_summary_for_mapping(wandb_run, f"{prefix}/{key}", value)
            continue
        wandb_run.summary[f"{prefix}/{key}"] = value


def _build_summary(results: list[PopgymSweepResult]) -> PopgymSweepSummary:
    ok_results = [result for result in results if result.status == "ok"]
    family_return_deltas: dict[str, list[float]] = defaultdict(list)
    family_length_deltas: dict[str, list[float]] = defaultdict(list)
    difficulty_return_deltas: dict[str, list[float]] = defaultdict(list)
    difficulty_length_deltas: dict[str, list[float]] = defaultdict(list)

    for result in ok_results:
        family = _env_family(result.env_id)
        difficulty = _env_difficulty(result.env_id)
        family_return_deltas[family].append(float(result.return_delta))
        family_length_deltas[family].append(float(result.length_delta))
        difficulty_return_deltas[difficulty].append(float(result.return_delta))
        difficulty_length_deltas[difficulty].append(float(result.length_delta))

    return_deltas = [float(result.return_delta) for result in ok_results]
    length_deltas = [float(result.length_delta) for result in ok_results]
    train_wall_secs = [float(result.train_wall_sec) for result in ok_results]
    train_wall_sps = [float(result.train_wall_sps) for result in ok_results]
    sorted_by_return_delta = sorted(ok_results, key=lambda result: float(result.return_delta))

    return PopgymSweepSummary(
        total_envs=len(results),
        ok_envs=len(ok_results),
        unsupported_envs=sum(result.status == "unsupported" for result in results),
        failed_envs=sum(result.status == "failed" for result in results),
        total_train_wall_sec=float(sum(train_wall_secs)),
        mean_train_wall_sec=float(np.mean(train_wall_secs)) if train_wall_secs else 0.0,
        mean_train_wall_sps=float(np.mean(train_wall_sps)) if train_wall_sps else 0.0,
        mean_return_delta=float(np.mean(return_deltas)) if return_deltas else 0.0,
        mean_length_delta=float(np.mean(length_deltas)) if length_deltas else 0.0,
        positive_return_delta_envs=sum(delta > 0 for delta in return_deltas),
        negative_return_delta_envs=sum(delta < 0 for delta in return_deltas),
        flat_return_delta_envs=sum(delta == 0 for delta in return_deltas),
        positive_length_delta_envs=sum(delta > 0 for delta in length_deltas),
        negative_length_delta_envs=sum(delta < 0 for delta in length_deltas),
        flat_length_delta_envs=sum(delta == 0 for delta in length_deltas),
        family_mean_return_delta={
            family: float(np.mean(values)) for family, values in sorted(family_return_deltas.items())
        },
        family_mean_length_delta={
            family: float(np.mean(values)) for family, values in sorted(family_length_deltas.items())
        },
        difficulty_mean_return_delta={
            difficulty: float(np.mean(values)) for difficulty, values in sorted(difficulty_return_deltas.items())
        },
        difficulty_mean_length_delta={
            difficulty: float(np.mean(values)) for difficulty, values in sorted(difficulty_length_deltas.items())
        },
        top_return_delta_envs={
            result.env_id: float(result.return_delta) for result in sorted_by_return_delta[-5:][::-1]
        },
        bottom_return_delta_envs={result.env_id: float(result.return_delta) for result in sorted_by_return_delta[:5]},
    )


def _write_summary(path: Path, summary: PopgymSweepSummary) -> None:
    path.write_text(summary.model_dump_json(indent=2) + "\n")


def _run_single_env(args: argparse.Namespace) -> PopgymSweepResult:
    assert args.env_id is not None
    sweep_run = args.run or auto_run_name(prefix="local.popgym_sweep")
    output_path = (
        Path(args.output)
        if args.output is not None
        else Path("train_dir") / sweep_run / "per_env" / f"{_sanitize_env_id(args.env_id)}.json"
    )
    run_name = _run_name_for_env(sweep_run, args.env_id)

    recipe_module = _load_recipe_module(str(args.recipe_module))
    recipe_kwargs = _recipe_kwargs_for_env(args.env_id)
    if args.policy_architecture is not None and _recipe_accepts_policy_architecture(recipe_module):
        recipe_kwargs["policy_architecture"] = args.policy_architecture
    tool = recipe_module.train(**recipe_kwargs)
    tool.run = run_name
    tool.system.device = args.device
    tool.system.local_only = True
    tool.stats_server_uri = None
    tool.checkpointer.epoch_interval = 1_000_000
    tool.stats_reporter.report_to_console = False

    if args.train_wandb:
        tool.wandb = _make_train_wandb_config(sweep_run, run_name, args.env_id, enabled=True)
    else:
        tool.wandb = WandbConfig.Off()
        tool.stats_reporter.report_to_wandb = False
        tool.evaluator.epoch_interval = 0
        tool.evaluator.evaluate_local = False

    target_epochs, target_timesteps = _resolve_rollout_budget(
        requested_total_timesteps=args.total_timesteps,
        min_epochs=args.min_epochs,
        batch_size=tool.trainer.batch_size,
        update_epochs=tool.trainer.update_epochs,
    )
    tool.checkpointer.epoch_interval = max(1, target_epochs)
    tool.trainer = tool.trainer.model_copy(update={"total_timesteps": target_timesteps})
    tool.apply_defaults_and_mutations({})

    assert tool.training_env.external is not None
    env_config = tool.training_env.external
    print(
        {
            "phase": "train_start",
            "env_id": args.env_id,
            "run_name": run_name,
            "batch_size": tool.trainer.batch_size,
            "update_epochs": tool.trainer.update_epochs,
            "target_epochs": target_epochs,
            "target_timesteps": tool.trainer.total_timesteps,
            "async_factor": tool.training_env.async_factor,
            "forward_pass_minibatch_target_size": tool.training_env.forward_pass_minibatch_target_size,
            "recipe_module": str(args.recipe_module),
        },
        flush=True,
    )

    started = time.monotonic()
    if args.launcher == "run_sh":
        train_command = _run_sh_training_command(
            env_id=args.env_id,
            run_name=run_name,
            target_epochs=target_epochs,
            target_timesteps=int(tool.trainer.total_timesteps),
            device=str(args.device),
            policy_architecture=args.policy_architecture,
            train_wandb=bool(args.train_wandb),
            master_port=int(args.master_port_base),
            num_gpus=int(args.num_gpus),
            recipe_module=str(args.recipe_module),
        )
        exit_code = subprocess.run(
            train_command,
            cwd=Path(__file__).resolve().parents[2],
            env={
                **os.environ,
                "TORCHDYNAMO_DISABLE": "1",
                "PYTHONUNBUFFERED": "1",
                "NUM_GPUS": str(args.num_gpus),
                "MASTER_PORT": str(args.master_port_base),
            },
            check=False,
        ).returncode
    else:
        exit_code = tool.invoke({})
    train_wall_sec = time.monotonic() - started
    if exit_code != 0:
        raise SystemExit(exit_code)

    checkpoint_manager = CheckpointManager(run=run_name, system_cfg=tool.system)
    policy_uri = _latest_checkpoint_uri(run_name, checkpoint_manager.checkpoint_dir)

    env_info = inspect_external_env(tool.training_env.external)
    policy_spec = policy_spec_from_uri(policy_uri, device=str(tool.system.device))
    policy = initialize_or_load_policy(env_info.policy_env_info, policy_spec, device_override=str(tool.system.device))
    if not isinstance(policy, Policy):
        raise TypeError(f"expected Policy, got {type(policy).__name__}")
    policy.eval()

    trained_returns: list[float] = []
    trained_lengths: list[int] = []
    random_returns: list[float] = []
    random_lengths: list[int] = []
    for episode_idx in range(args.episodes):
        episode_seed = args.seed_base + episode_idx
        trained_return, trained_length = _run_policy_episode(
            policy,
            env_config=env_config,
            seed=episode_seed,
        )
        random_return, random_length = _run_random_episode(
            env_config=env_config,
            seed=episode_seed,
        )
        trained_returns.append(trained_return)
        trained_lengths.append(trained_length)
        random_returns.append(random_return)
        random_lengths.append(random_length)

    trained_return_mean, trained_return_std = _summarize(trained_returns)
    trained_length_mean, trained_length_std = _summarize(trained_lengths)
    random_return_mean, random_return_std = _summarize(random_returns)
    random_length_mean, random_length_std = _summarize(random_lengths)

    result = PopgymSweepResult(
        status="ok",
        env_id=args.env_id,
        policy_architecture=args.policy_architecture,
        run_name=run_name,
        policy_uri=policy_uri,
        episodes=args.episodes,
        target_epochs=target_epochs,
        target_timesteps=tool.trainer.total_timesteps,
        batch_size=tool.trainer.batch_size,
        minibatch_size=tool.trainer.minibatch_size,
        bptt_horizon=tool.trainer.bptt_horizon,
        update_epochs=tool.trainer.update_epochs,
        async_factor=tool.training_env.async_factor,
        forward_pass_minibatch_target_size=tool.training_env.forward_pass_minibatch_target_size,
        train_wall_sec=train_wall_sec,
        train_wall_sps=float(tool.trainer.total_timesteps) / train_wall_sec,
        trained_return_mean=trained_return_mean,
        trained_return_std=trained_return_std,
        trained_length_mean=trained_length_mean,
        trained_length_std=trained_length_std,
        random_return_mean=random_return_mean,
        random_return_std=random_return_std,
        random_length_mean=random_length_mean,
        random_length_std=random_length_std,
        return_delta=trained_return_mean - random_return_mean,
        length_delta=trained_length_mean - random_length_mean,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(result.model_dump_json(indent=2) + "\n")
    print(
        {
            "phase": "train_done",
            "env_id": args.env_id,
            "run_name": run_name,
            "train_wall_sec": round(train_wall_sec, 3),
            "train_wall_sps": round(float(result.train_wall_sps), 3),
            "trained_return_mean": round(trained_return_mean, 3),
            "random_return_mean": round(random_return_mean, 3),
            "trained_length_mean": round(trained_length_mean, 3),
            "random_length_mean": round(random_length_mean, 3),
        },
        flush=True,
    )
    return result


def _single_env_command(
    *,
    script_path: Path,
    sweep_run: str,
    output_path: Path,
    env_id: str,
    args: argparse.Namespace,
) -> list[str]:
    command = [
        sys.executable,
        str(script_path),
        "--env-id",
        env_id,
        "--run",
        sweep_run,
        "--output",
        str(output_path),
        "--episodes",
        str(args.episodes),
        "--seed-base",
        str(args.seed_base),
        "--min-epochs",
        str(args.min_epochs),
        "--total-timesteps",
        str(args.total_timesteps),
        "--device",
        str(args.device),
        "--recipe-module",
        str(args.recipe_module),
        "--launcher",
        str(args.launcher),
        "--num-gpus",
        str(args.num_gpus),
        "--master-port-base",
        str(args.master_port_base),
    ]
    if args.policy_architecture is not None:
        command.extend(["--policy-architecture", str(args.policy_architecture)])
    command.append("--train-wandb" if args.train_wandb else "--no-train-wandb")
    return command


def _run_sh_training_command(
    *,
    env_id: str,
    run_name: str,
    target_epochs: int,
    target_timesteps: int,
    device: str,
    policy_architecture: str | None,
    train_wandb: bool,
    master_port: int,
    num_gpus: int,
    recipe_module: str,
) -> list[str]:
    command = [
        "./devops/run.sh",
        f"{recipe_module}.train",
        f"run={run_name}",
        f"env_id={env_id}",
        f"system.device={device}",
        "system.local_only=true",
        f"checkpointer.epoch_interval={target_epochs}",
        f"trainer.total_timesteps={target_timesteps}",
        "stats_reporter.report_to_console=false",
    ]
    if policy_architecture is not None and _recipe_accepts_policy_architecture(_load_recipe_module(recipe_module)):
        command.append(f"policy_architecture={policy_architecture}")
    if train_wandb:
        command.append("wandb.enabled=true")
    else:
        command.extend(
            [
                "wandb.enabled=false",
                "stats_reporter.report_to_wandb=false",
                "evaluator.epoch_interval=0",
                "evaluator.evaluate_local=false",
            ]
        )

    for key, value in _recipe_kwargs_for_env(env_id).items():
        if key == "env_id":
            continue
        if isinstance(value, bool):
            command.append(f"{key}={'true' if value else 'false'}")
        else:
            command.append(f"{key}={value}")

    _ = master_port
    _ = num_gpus
    return command


def _run_sweep(args: argparse.Namespace) -> int:
    sweep_run = args.run or auto_run_name(prefix="local.popgym_sweep")
    output_dir = Path(args.output_dir) if args.output_dir is not None else Path("train_dir") / sweep_run
    output_dir.mkdir(parents=True, exist_ok=True)
    per_env_dir = output_dir / "per_env"
    log_dir = output_dir / "logs"
    per_env_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / "results.jsonl"
    summary_path = output_dir / "summary.json"
    config_path = output_dir / "config.json"
    results_path.touch()
    summary_path.touch()

    env_ids = _select_env_ids(
        _list_popgym_env_ids(),
        env_slice_count=int(args.env_slice_count),
        env_slice_index=int(args.env_slice_index),
    )
    config_path.write_text(
        json.dumps(
            {
                "run": sweep_run,
                "output_dir": str(output_dir),
                "episodes": args.episodes,
                "seed_base": args.seed_base,
                "min_epochs": args.min_epochs,
                "total_timesteps": args.total_timesteps,
                "device": args.device,
                "env_slice_count": int(args.env_slice_count),
                "env_slice_index": int(args.env_slice_index),
                "recipe_module": args.recipe_module,
                "policy_architecture": args.policy_architecture,
                "wandb": bool(args.wandb),
                "train_wandb": bool(args.train_wandb),
                "env_ids": env_ids,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )

    env = os.environ.copy()
    env["TORCHDYNAMO_DISABLE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    script_path = Path(__file__).resolve()
    counts: Counter[str] = Counter()
    results: list[PopgymSweepResult] = []

    wandb_config = _make_sweep_wandb_config(sweep_run, output_dir, enabled=bool(args.wandb))
    with WandbContext(
        wandb_config,
        {
            "run": sweep_run,
            "episodes": int(args.episodes),
            "seed_base": int(args.seed_base),
            "min_epochs": int(args.min_epochs),
            "total_timesteps": int(args.total_timesteps),
            "device": str(args.device),
            "env_slice_count": int(args.env_slice_count),
            "env_slice_index": int(args.env_slice_index),
            "recipe_module": str(args.recipe_module),
            "policy_architecture": args.policy_architecture,
            "env_ids": env_ids,
            "train_wandb": bool(args.train_wandb),
        },
        run_config_name="popgym_sweep",
    ) as wandb_run:
        if wandb_run is not None:
            _save_sweep_artifacts_to_wandb(output_dir, wandb_run)

        print({"phase": "sweep_start", "run": sweep_run, "env_count": len(env_ids)}, flush=True)

        for completed_before, env_id in enumerate(env_ids):
            reason = _unsupported_reason(env_id)
            if reason is not None:
                result = PopgymSweepResult(status="unsupported", env_id=env_id, reason=reason)
            else:
                output_path = per_env_dir / f"{_sanitize_env_id(env_id)}.json"
                log_path = log_dir / f"{_sanitize_env_id(env_id)}.log"
                print(
                    {"phase": "env_start", "env_id": env_id, "completed": completed_before, "total": len(env_ids)},
                    flush=True,
                )
                with log_path.open("w") as log_handle:
                    process = subprocess.run(
                        _single_env_command(
                            script_path=script_path,
                            sweep_run=sweep_run,
                            output_path=output_path,
                            env_id=env_id,
                            args=args,
                        ),
                        cwd=script_path.parents[2],
                        env=env,
                        stdout=log_handle,
                        stderr=subprocess.STDOUT,
                        check=False,
                    )
                if process.returncode == 0 and output_path.exists():
                    result = PopgymSweepResult.model_validate_json(output_path.read_text())
                else:
                    result = PopgymSweepResult(
                        status="failed",
                        env_id=env_id,
                        log_path=str(log_path),
                        returncode=process.returncode,
                    )

            counts[result.status] += 1
            results.append(result)
            _append_jsonl(results_path, result)
            completed = completed_before + 1

            if wandb_run is not None:
                wandb_run.log(
                    _wandb_payload_for_result(result, completed=completed, total=len(env_ids), counts=counts),
                    step=completed,
                )
                _update_wandb_summary_for_result(wandb_run, result)

            print(
                {
                    "phase": "env_done",
                    "env_id": env_id,
                    "status": result.status,
                    "completed": completed,
                    "total": len(env_ids),
                },
                flush=True,
            )

        summary = _build_summary(results)
        _write_summary(summary_path, summary)
        if wandb_run is not None:
            _update_wandb_summary_for_mapping(wandb_run, "sweep", summary.model_dump(mode="json"))
            table = wandb.Table(
                columns=[
                    "env_id",
                    "status",
                    "train_wall_sec",
                    "train_wall_sps",
                    "trained_return_mean",
                    "random_return_mean",
                    "return_delta",
                    "trained_length_mean",
                    "random_length_mean",
                    "length_delta",
                ]
            )
            for result in results:
                table.add_data(
                    result.env_id,
                    result.status,
                    result.train_wall_sec,
                    result.train_wall_sps,
                    result.trained_return_mean,
                    result.random_return_mean,
                    result.return_delta,
                    result.trained_length_mean,
                    result.random_length_mean,
                    result.length_delta,
                )
            wandb_run.log({"sweep/results_table": table}, step=len(env_ids))

        print(
            {
                "phase": "sweep_done",
                "run": sweep_run,
                "results_path": str(results_path),
                "summary_path": str(summary_path),
            },
            flush=True,
        )
    return 0


def main() -> int:
    args = _parse_args()
    if args.env_id is not None:
        _run_single_env(args)
        return 0
    return _run_sweep(args)


if __name__ == "__main__":
    raise SystemExit(main())
