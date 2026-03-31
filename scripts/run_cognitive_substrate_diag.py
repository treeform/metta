#!/usr/bin/env python3

from __future__ import annotations

import argparse
import faulthandler
import signal
import sys
from pathlib import Path

import torch

from metta.common.wandb.context import WandbConfig
from recipes.experiment import cognitive_substrate_popgym


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a fast local CognitiveSubstrate diagnostic on CartPole or POPGym."
    )
    parser.add_argument("--kind", choices=["cartpole", "popgym"], required=True)
    parser.add_argument("--env-id", default="", help="Required for POPGym if you want a non-default task.")
    parser.add_argument("--run-name", required=True)
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--data-dir", default="./train_dir")
    parser.add_argument("--total-timesteps", type=int, default=8192)
    parser.add_argument("--batch-size", type=int, default=4096)
    parser.add_argument("--minibatch-size", type=int, default=1024)
    parser.add_argument("--bptt-horizon", type=int, default=32)
    parser.add_argument("--update-epochs", type=int, default=1)
    parser.add_argument("--forward-pass-minibatch-target-size", type=int, default=64)
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--async-factor", type=int, default=2)
    parser.add_argument("--eval-interval", type=int, default=1)
    parser.add_argument("--eval-episodes", type=int, default=3)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument(
        "--dump-after-seconds",
        type=int,
        default=0,
        help="If set, dump all thread stacks after this many seconds.",
    )
    return parser.parse_args()


def build_tool(args: argparse.Namespace):
    if args.kind == "cartpole":
        tool = cognitive_substrate_popgym.train(env_id="CartPole-v1")
    else:
        env_id = args.env_id or "popgym-HigherLowerEasy-v0"
        tool = cognitive_substrate_popgym.train(env_id=env_id)

    tool.run = args.run_name
    tool.system = tool.system.model_copy(
        update={
            "local_only": True,
            "device": args.device,
            "vectorization": "multiprocessing",
            "data_dir": Path(args.data_dir),
            "seed": args.seed,
        }
    )
    tool.wandb = WandbConfig.Off()
    tool.stats_server_uri = None
    tool.stats_reporter = tool.stats_reporter.model_copy(
        update={
            "report_to_console": True,
            "report_to_wandb": False,
        }
    )
    tool.trainer = tool.trainer.model_copy(
        update={
            "total_timesteps": args.total_timesteps,
            "batch_size": args.batch_size,
            "minibatch_size": args.minibatch_size,
            "bptt_horizon": args.bptt_horizon,
            "update_epochs": args.update_epochs,
        }
    )
    tool.training_env = tool.training_env.model_copy(
        update={
            "vectorization": "multiprocessing",
            "num_workers": args.num_workers,
            "auto_workers": False,
            "async_factor": args.async_factor,
            "forward_pass_minibatch_target_size": args.forward_pass_minibatch_target_size,
            "seed": args.seed,
        }
    )
    tool.evaluator = tool.evaluator.model_copy(
        update={
            "epoch_interval": args.eval_interval,
            "evaluate_local": True,
            "num_external_episodes": args.eval_episodes,
            "allow_eval_without_stats": True,
            "skip_git_check": True,
        }
    )
    tool.checkpointer = tool.checkpointer.model_copy(update={"epoch_interval": args.eval_interval})

    optimizer = tool.policy_assets["learner0"].optimizer
    assert optimizer is not None
    tool.policy_assets["learner0"].optimizer = optimizer.model_copy(
        update={
            "type": "adam",
            "learning_rate": args.learning_rate,
            "weight_decay": 0.0,
        }
    )

    return tool


def main() -> int:
    args = parse_args()
    torch.set_num_threads(1)
    if args.dump_after_seconds > 0:
        faulthandler.enable(all_threads=True)
        faulthandler.register(signal.SIGUSR1, file=sys.stderr, all_threads=True)
        faulthandler.dump_traceback_later(args.dump_after_seconds, repeat=False)

    tool = build_tool(args)
    tool.apply_defaults_and_mutations({"run": args.run_name})
    return int(tool.invoke({"run": args.run_name}) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
