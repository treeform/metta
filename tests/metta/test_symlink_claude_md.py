"""Tests for metta codebase symlink-claude-md command."""

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from metta.setup.tools.codebase import app

runner = CliRunner()


@pytest.fixture
def fake_repo(tmp_path: Path) -> Path:
    """Create a fake repo with an AGENTS.md file."""
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Agents\n")

    # git ls-files needs a git repo
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "add", "AGENTS.md"], cwd=tmp_path, capture_output=True, check=True)
    return tmp_path


def _invoke(args: list[str], repo_root: Path):
    with patch("metta.setup.tools.codebase.get_repo_root", return_value=repo_root):
        return runner.invoke(app, ["symlink-claude-md", *args])


def test_creates_missing_symlink(fake_repo: Path) -> None:
    result = _invoke([], fake_repo)
    assert result.exit_code == 0
    claude = fake_repo / "CLAUDE.md"
    assert claude.is_symlink()
    assert claude.resolve() == (fake_repo / "AGENTS.md").resolve()


def test_check_fails_when_missing(fake_repo: Path) -> None:
    result = _invoke(["--check"], fake_repo)
    assert result.exit_code == 1
    assert "Missing" in result.output


def test_check_passes_when_symlink_exists(fake_repo: Path) -> None:
    claude = fake_repo / "CLAUDE.md"
    claude.symlink_to("AGENTS.md")
    result = _invoke(["--check"], fake_repo)
    assert result.exit_code == 0


def test_dangling_symlink_is_replaced(fake_repo: Path) -> None:
    """Regression: dangling CLAUDE.md symlink should be replaced, not crash."""
    claude = fake_repo / "CLAUDE.md"
    claude.symlink_to("NONEXISTENT.md")  # dangling symlink
    assert claude.is_symlink()
    assert not claude.exists()  # dangling

    result = _invoke([], fake_repo)
    assert result.exit_code == 0
    assert claude.is_symlink()
    assert claude.resolve() == (fake_repo / "AGENTS.md").resolve()


def test_wrong_symlink_target_is_replaced(fake_repo: Path) -> None:
    """Regression: CLAUDE.md symlink pointing to wrong file should be replaced."""
    other = fake_repo / "OTHER.md"
    other.write_text("other\n")
    claude = fake_repo / "CLAUDE.md"
    claude.symlink_to("OTHER.md")

    result = _invoke([], fake_repo)
    assert result.exit_code == 0
    assert claude.resolve() == (fake_repo / "AGENTS.md").resolve()


def test_non_symlink_file_exits_nonzero(fake_repo: Path) -> None:
    """Regression: fix mode should fail when non-symlink CLAUDE.md files remain."""
    claude = fake_repo / "CLAUDE.md"
    claude.write_text("I am a real file\n")

    result = _invoke([], fake_repo)
    assert result.exit_code == 1
    assert "skip" in result.output
