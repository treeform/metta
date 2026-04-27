"""Test that a metta-trained checkpoint can be bundled for cogames submission."""

import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import pytest
import typer
from click import Command

from cogames.cli.policy import PolicySpec
from cogames.cli.submit import create_bundle, create_submission_zip
from metta.agent.mocks import MockAgent, MockArchitecture
from metta.rl.checkpoint_manager import write_checkpoint_bundle
from mettagrid.base_config import Config
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.policy.submission import POLICY_SPEC_FILENAME
from mettagrid.runner.episode_runner import run_episode_isolated
from mettagrid.runner.types import EpisodeSpec

REPO_ROOT = Path(__file__).resolve().parents[2]
SETUP_SCRIPT = Path("cogames-agents/trained_setup_script.py")
AGENT_DIR = Path("agent")


@pytest.fixture
def checkpoint_dir(tmp_path: Path) -> Path:
    checkpoint = tmp_path / "test_run:v1"
    architecture = MockArchitecture()
    policy = MockAgent()
    write_checkpoint_bundle(
        checkpoint,
        architecture_spec=architecture.to_spec(),
        state_dict=policy.state_dict(),
        policy_env_interface=PolicyEnvInterface.from_mg_cfg(MettaGridConfig()),
    )
    return checkpoint


@pytest.fixture
def second_checkpoint_dir(tmp_path: Path) -> Path:
    checkpoint = tmp_path / "second_run:v1"
    architecture = MockArchitecture(action_probs_config=Config())
    policy = MockAgent()
    write_checkpoint_bundle(
        checkpoint,
        architecture_spec=architecture.to_spec(),
        state_dict=policy.state_dict(),
        policy_env_interface=PolicyEnvInterface.from_mg_cfg(MettaGridConfig()),
    )
    return checkpoint


def _create_bundle_workdir(tmp_path: Path) -> Path:
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    shutil.copytree(REPO_ROOT / AGENT_DIR, workdir / AGENT_DIR, symlinks=True)
    setup_dest = workdir / SETUP_SCRIPT
    setup_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / SETUP_SCRIPT, setup_dest)
    return workdir


def _create_bundle_zip(output: Path, checkpoint_dir: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    ctx = typer.Context(Command("upload"))
    old_cwd = os.getcwd()
    os.chdir(REPO_ROOT)
    try:
        return create_bundle(
            ctx=ctx,
            policy=checkpoint_dir.as_uri(),
            output=output,
            include_files=[str(AGENT_DIR)],
            setup_script=str(SETUP_SCRIPT),
        )
    finally:
        os.chdir(old_cwd)


def _create_fixed_assignment_bundle_zip(workdir: Path, checkpoint_dirs: list[Path]) -> Path:
    bundled_paths: list[Path] = []
    for idx, checkpoint_dir in enumerate(checkpoint_dirs):
        dest = Path("bundles") / f"policy_{idx}.zip"
        _create_bundle_zip(workdir / dest, checkpoint_dir)
        bundled_paths.append(dest)

    manifest_path = Path("fixed_assignment_manifest.json")
    manifest_abs_path = workdir / manifest_path
    manifest_abs_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_abs_path.write_text(
        json.dumps(
            {
                "bundle_paths": [str(path) for path in bundled_paths],
                "assignments": [0, 0, 0, 0, 1, 1, 1, 1],
            }
        )
    )

    policy_spec = PolicySpec(
        class_path="metta.agent.policies.fixed_assignment_checkpoint.FixedAssignmentCheckpointPolicy",
        data_path=str(manifest_path),
        init_kwargs={},
    )

    include_paths = [manifest_path, SETUP_SCRIPT, AGENT_DIR, *bundled_paths]
    validated = [p for p in include_paths if (workdir / p).exists()]

    old_cwd = os.getcwd()
    os.chdir(workdir)
    try:
        return create_submission_zip(validated, policy_spec, setup_script=str(SETUP_SCRIPT))
    finally:
        os.chdir(old_cwd)


def test_trained_agent_bundle_structure(tmp_path: Path, checkpoint_dir: Path):
    """Bundle zip contains agent/, setup script, weights, and correct policy_spec."""
    zip_path = _create_bundle_zip(tmp_path / "bundle.zip", checkpoint_dir)

    assert zip_path.exists()
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()

        assert POLICY_SPEC_FILENAME in names
        spec_data = json.loads(zf.read(POLICY_SPEC_FILENAME))
        assert spec_data["class_path"] == "metta.agent.policy.CheckpointPolicy"
        assert spec_data["setup_script"] == str(SETUP_SCRIPT)
        default_obs = MettaGridConfig().game.obs
        assert tuple(spec_data["policy_env_interface"]["observation_shape"]) == (
            default_obs.num_tokens,
            default_obs.token_dim,
        )

        agent_files = [n for n in names if n.startswith("agent/")]
        assert len(agent_files) > 0, "agent/ directory missing from bundle"
        assert any("pyproject.toml" in f for f in agent_files), "agent/pyproject.toml missing"
        assert any("policy.py" in f for f in agent_files), "agent policy.py missing"
        assert any("utils.py" in f for f in agent_files), "agent utils.py missing"

        setup_files = [n for n in names if "trained_setup_script.py" in n]
        assert len(setup_files) > 0, "setup script missing from bundle"

        weight_files = [n for n in names if n.endswith("weights.safetensors")]
        assert len(weight_files) > 0, "weights file missing from bundle"

    zip_path.unlink()


def test_trained_agent_bundle_validates(tmp_path: Path, checkpoint_dir: Path):
    """Bundle loads and runs in an isolated policy server."""
    zip_path = _create_bundle_zip(tmp_path / "bundle.zip", checkpoint_dir)

    env_cfg = MettaGridConfig()
    env_cfg.game.max_steps = 10
    spec = EpisodeSpec(
        policy_uris=[zip_path.as_uri()],
        assignments=[0] * env_cfg.game.num_agents,
        env=env_cfg,
        seed=42,
        max_action_time_ms=10000,
    )

    with tempfile.NamedTemporaryFile(suffix=".json", delete=True) as results_file:
        result = run_episode_isolated(spec, Path(results_file.name))
        assert result.steps > 0

    zip_path.unlink()


def test_fixed_assignment_trained_agent_bundle_validates(
    tmp_path: Path,
    checkpoint_dir: Path,
    second_checkpoint_dir: Path,
):
    workdir = _create_bundle_workdir(tmp_path)
    zip_path = _create_fixed_assignment_bundle_zip(workdir, [checkpoint_dir, second_checkpoint_dir])

    env_cfg = MettaGridConfig()
    env_cfg.game.num_agents = 8
    env_cfg.game.max_steps = 10
    spec = EpisodeSpec(
        policy_uris=[zip_path.as_uri()],
        assignments=[0] * env_cfg.game.num_agents,
        env=env_cfg,
        seed=42,
        max_action_time_ms=10000,
    )

    with tempfile.NamedTemporaryFile(suffix=".json", delete=True) as results_file:
        result = run_episode_isolated(spec, Path(results_file.name))
        assert result.steps > 0

    zip_path.unlink()
