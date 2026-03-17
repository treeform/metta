import subprocess
from pathlib import Path

import pytest

from metta.setup.cogents_sync import empty_cogents_paths, missing_cogents_paths
from metta.setup.components.cogents import SYMLINKS, CogentsSetup

pytestmark = pytest.mark.setup


def test_missing_cogents_paths_reports_missing_directories(tmp_path: Path) -> None:
    (tmp_path / "skills").mkdir()

    assert missing_cogents_paths(tmp_path) == ["subagents", "prompts"]


def test_empty_cogents_paths_reports_directory_only_checkout(tmp_path: Path) -> None:
    for path_name in ("skills", "subagents", "prompts"):
        (tmp_path / path_name).mkdir(parents=True)

    assert empty_cogents_paths(tmp_path) == ["skills", "subagents", "prompts"]


def test_cogents_setup_check_installed_requires_checkout_layout(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    cogents_root = tmp_path / "cogents"
    (cogents_root / ".git").mkdir(parents=True)
    for path_name in ("skills", "subagents", "prompts"):
        (cogents_root / path_name).mkdir()

    for link_rel, target_subdir in SYMLINKS.items():
        link = repo_root / link_rel
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(cogents_root / target_subdir)

    setup = CogentsSetup()
    setup.repo_root = repo_root

    assert not setup.check_installed()

    (cogents_root / "skills" / "example").mkdir()
    (cogents_root / "skills" / "example" / "SKILL.md").write_text("# Example\n", encoding="utf-8")
    (cogents_root / "subagents" / "example.md").write_text("# Example\n", encoding="utf-8")
    (cogents_root / "prompts" / "example.md").write_text("# Example\n", encoding="utf-8")

    assert setup.check_installed()

    (cogents_root / "prompts" / "example.md").unlink()
    (cogents_root / "prompts").rmdir()

    assert not setup.check_installed()


def test_cogents_setup_skips_diverged_main_checkout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    setup = CogentsSetup()
    warnings: list[str] = []
    commands: list[list[str]] = []

    def fake_run_command(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(cmd)
        if cmd[-2:] == ["branch", "--show-current"]:
            return subprocess.CompletedProcess(cmd, 0, "main\n", "")
        if cmd[-1] == "--short":
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[-2:] == ["fetch", "origin"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[-1] == "HEAD..origin/main":
            return subprocess.CompletedProcess(cmd, 0, "3\n", "")
        if cmd[-1] == "origin/main..HEAD":
            return subprocess.CompletedProcess(cmd, 0, "1\n", "")
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(setup, "run_command", fake_run_command)
    monkeypatch.setattr("metta.setup.components.cogents.warning", warnings.append)

    setup._sync_existing_checkout(tmp_path / "cogents", non_interactive=False)

    assert ["git", "-C", str(tmp_path / "cogents"), "merge", "--ff-only", "origin/main"] not in commands
    assert warnings == ["Cogents repo has local commits on main; skipping auto-update."]
