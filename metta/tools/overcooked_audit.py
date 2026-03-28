"""Recipe tool wrappers for Overcooked headless audit and balance sweep."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from pydantic import Field

from metta.common.tool import Tool

logger = logging.getLogger(__name__)


def _run_python_module(module: str, args: list[str]) -> int:
    cmd = [sys.executable, "-m", module, *args]
    logger.info("Running Overcooked headless command: %s", " ".join(cmd))
    completed = subprocess.run(cmd, check=False)
    return completed.returncode


class OvercookedAuditTool(Tool):
    """Run `metta.games.overcooked.audit` through the tool runner."""

    policy_uri: str | None = None
    variants: str | None = None
    episodes: int = Field(default=3, ge=1)
    max_steps: int = Field(default=300, ge=1)
    num_agents: int = Field(default=1, ge=1)
    seed: int = Field(default=7, ge=0)
    enforce_gates: bool = False
    gate_profile: str = "default"
    enforce_mechanics: bool = False
    mechanics_profile: str = "core"
    min_completion_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    min_mechanics_score: float = Field(default=1.0, ge=0.0, le=1.0)
    baseline_policy_uri: str = "metta://policy/random"
    release_check: bool = False
    release_suite: str = "default"
    release_seeds: str = "7,11,13"
    release_episodes_per_seed: int = Field(default=2, ge=1)
    release_min_pass_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    output_json: str | None = None
    episodes_jsonl: str | None = None
    detailed_episode_json: str | None = None

    def invoke(self, args: dict[str, str]) -> int | None:
        del args
        cmd: list[str] = [
            "--episodes",
            str(self.episodes),
            "--max-steps",
            str(self.max_steps),
            "--num-agents",
            str(self.num_agents),
            "--seed",
            str(self.seed),
            "--gate-profile",
            self.gate_profile,
            "--mechanics-profile",
            self.mechanics_profile,
            "--min-completion-rate",
            str(self.min_completion_rate),
            "--min-mechanics-score",
            str(self.min_mechanics_score),
            "--baseline-policy-uri",
            self.baseline_policy_uri,
            "--release-suite",
            self.release_suite,
            "--release-seeds",
            self.release_seeds,
            "--release-episodes-per-seed",
            str(self.release_episodes_per_seed),
            "--release-min-pass-rate",
            str(self.release_min_pass_rate),
        ]
        for flag, value in (
            ("--policy-uri", self.policy_uri),
            ("--variants", self.variants),
        ):
            if value is not None:
                cmd.extend([flag, value])
        for enabled, flag in (
            (self.enforce_gates, "--enforce-gates"),
            (self.enforce_mechanics, "--enforce-mechanics"),
            (self.release_check, "--release-check"),
        ):
            if enabled:
                cmd.append(flag)
        for flag, value in (
            ("--output-json", self.output_json),
            ("--episodes-jsonl", self.episodes_jsonl),
            ("--detailed-episode-json", self.detailed_episode_json),
        ):
            if value is None:
                continue
            output_path = Path(value)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            cmd.extend([flag, str(output_path)])
        return _run_python_module("metta.games.overcooked.audit", cmd)


class OvercookedBalanceSweepTool(Tool):
    """Run `metta.games.overcooked.balance_sweep` through the tool runner."""

    policy_uri: str | None = None
    baseline_policy_uri: str = "metta://policy/random"
    scenario_suite: str = "default"
    agent_counts: str = "1,2,3,4"
    seeds: str = "7,11,13"
    episodes_per_seed: int = Field(default=2, ge=1)
    max_steps: int = Field(default=300, ge=1)
    min_pass_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    enforce_gates: bool = False
    scale_multi_agent_sps: bool = True
    require_completion: bool = False
    recommend_thresholds: bool = False
    output_json: str | None = None

    def invoke(self, args: dict[str, str]) -> int | None:
        del args
        cmd: list[str] = [
            "--baseline-policy-uri",
            self.baseline_policy_uri,
            "--scenario-suite",
            self.scenario_suite,
            "--agent-counts",
            self.agent_counts,
            "--seeds",
            self.seeds,
            "--episodes-per-seed",
            str(self.episodes_per_seed),
            "--max-steps",
            str(self.max_steps),
        ]
        if self.policy_uri is not None:
            cmd.extend(["--policy-uri", self.policy_uri])
        if self.min_pass_rate is not None:
            cmd.extend(["--min-pass-rate", str(self.min_pass_rate)])
        for enabled, flag in (
            (self.enforce_gates, "--enforce-gates"),
            (not self.scale_multi_agent_sps, "--no-scale-multi-agent-sps"),
            (self.require_completion, "--require-completion"),
            (self.recommend_thresholds, "--recommend-thresholds"),
        ):
            if enabled:
                cmd.append(flag)
        if self.output_json is not None:
            output_path = Path(self.output_json)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            cmd.extend(["--output-json", str(output_path)])
        return _run_python_module("metta.games.overcooked.balance_sweep", cmd)
