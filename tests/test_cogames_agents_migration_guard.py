from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from mettagrid.policy.loader import resolve_policy_class_path
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri


def test_cogames_agents_import_points_to_agent_policies() -> None:
    with pytest.raises(ImportError) as exc_info:
        importlib.import_module("cogames_agents")

    message = str(exc_info.value)
    assert "Metta-AI/agent-policies" in message
    assert "cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy" in message
    assert "cogames_agents.policy.nim_agents.agents.ThinkyAgentsMultiPolicy" in message


def test_old_policy_short_names_resolve_to_external_cogames_agents_paths() -> None:
    assert resolve_policy_class_path("nlanky") == "cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy"
    assert resolve_policy_class_path("thinky") == "cogames_agents.policy.nim_agents.agents.ThinkyAgentsMultiPolicy"


def test_old_policy_metta_uri_resolves_to_external_cogames_agents_path() -> None:
    spec = policy_spec_from_uri("metta://policy/nlanky?miner=4&aligner=2&trace_agent=-1")

    assert spec.class_path == "cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy"
    assert spec.init_kwargs["miner"] == 4
    assert spec.init_kwargs["aligner"] == 2
    assert spec.init_kwargs["trace_agent"] == -1


def test_cogames_agents_guard_does_not_recurse_into_packaged_guard_copy(tmp_path: Path) -> None:
    package_dir = tmp_path / "cogames_agents"
    package_dir.mkdir()
    guard_source = Path(__file__).resolve().parents[1] / "cogames_agents" / "__init__.py"
    (package_dir / "__init__.py").write_text(guard_source.read_text())

    env = os.environ.copy()
    env["PYTHONPATH"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-c", "import cogames_agents"],
        check=False,
        capture_output=True,
        env=env,
        text=True,
    )

    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Metta-AI/agent-policies" in output
    assert "RecursionError" not in output
