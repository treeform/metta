"""Unit tests for Overcogged recipe audit tool wrappers."""

from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace

from metta.tools.overcogged_audit import OvercookedAuditTool, OvercookedBalanceSweepTool


def test_overcogged_audit_tool_builds_expected_command(monkeypatch, tmp_path) -> None:
    captured: dict[str, object] = {}

    def _fake_run(cmd: list[str], *, check: bool) -> SimpleNamespace:
        captured["cmd"] = cmd
        captured["check"] = check
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", _fake_run)

    output_json = tmp_path / "artifacts" / "audit.json"
    episodes_jsonl = tmp_path / "artifacts" / "episodes.jsonl"
    rc = OvercookedAuditTool(
        policy_uri="metta://policy/overcogged_agent",
        variants="hard,tight_hub",
        episodes=5,
        max_steps=320,
        num_agents=3,
        seed=11,
        enforce_gates=True,
        gate_profile="hard",
        enforce_mechanics=True,
        mechanics_profile="full",
        min_completion_rate=0.9,
        min_mechanics_score=0.8,
        baseline_policy_uri="metta://policy/random",
        release_check=True,
        release_suite="default",
        release_seeds="7,11",
        release_episodes_per_seed=2,
        release_min_pass_rate=1.0,
        output_json=str(output_json),
        episodes_jsonl=str(episodes_jsonl),
    ).invoke({})

    assert rc == 0
    assert captured["check"] is False
    cmd = captured["cmd"]
    assert cmd[:3] == [sys.executable, "-m", "metta.games.overcogged.audit"]
    assert "--policy-uri" in cmd
    assert "--variants" in cmd
    assert "--enforce-gates" in cmd
    assert "--enforce-mechanics" in cmd
    assert "--release-check" in cmd
    assert cmd[cmd.index("--output-json") + 1] == str(output_json)
    assert cmd[cmd.index("--episodes-jsonl") + 1] == str(episodes_jsonl)
    assert output_json.parent.exists()


def test_overcogged_balance_sweep_tool_builds_expected_command(monkeypatch, tmp_path) -> None:
    captured: dict[str, object] = {}

    def _fake_run(cmd: list[str], *, check: bool) -> SimpleNamespace:
        captured["cmd"] = cmd
        captured["check"] = check
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", _fake_run)

    output_json = tmp_path / "sweep" / "report.json"
    rc = OvercookedBalanceSweepTool(
        policy_uri="metta://policy/overcogged_agent",
        baseline_policy_uri="metta://policy/random",
        scenario_suite="default",
        agent_counts="1,2,4",
        seeds="7,11",
        episodes_per_seed=1,
        max_steps=220,
        min_pass_rate=1.0,
        enforce_gates=True,
        scale_multi_agent_sps=False,
        require_completion=True,
        recommend_thresholds=True,
        output_json=str(output_json),
    ).invoke({})

    assert rc == 0
    assert captured["check"] is False
    cmd = captured["cmd"]
    assert cmd[:3] == [sys.executable, "-m", "metta.games.overcogged.balance_sweep"]
    assert "--policy-uri" in cmd
    assert "--enforce-gates" in cmd
    assert "--no-scale-multi-agent-sps" in cmd
    assert "--require-completion" in cmd
    assert "--recommend-thresholds" in cmd
    assert cmd[cmd.index("--output-json") + 1] == str(output_json)
    assert output_json.parent.exists()
