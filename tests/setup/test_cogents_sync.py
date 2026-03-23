import subprocess
from pathlib import Path

import pytest

from metta.setup.cogents_sync import (
    empty_cogents_paths,
    missing_cogents_paths,
    missing_subagents,
    subagent_refs_in_skill,
    subagent_refs_in_skills_dir,
)
from metta.setup.components.cogents import SYMLINKS, CogentsSetup

pytestmark = pytest.mark.setup


def test_cogents_symlinks_include_codex_resources() -> None:
    assert SYMLINKS[".codex/agents"] == "subagents"
    assert SYMLINKS[".codex/resources"] == "prompts"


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


def test_subagent_refs_in_skill_extracts_filenames(tmp_path: Path) -> None:
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text(
        "Read your full agent definition at:\n"
        ".agent/subagents/_sub.rl.research.task-characterizer.md\n"
        "\n"
        "Then later:\n"
        ".agent/subagents/_sub.rl.research.librarian.md\n"
    )

    refs = subagent_refs_in_skill(skill_md)
    assert refs == {
        "_sub.rl.research.task-characterizer.md",
        "_sub.rl.research.librarian.md",
    }


def test_subagent_refs_ignores_non_subagent_paths(tmp_path: Path) -> None:
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text("No subagent references here, just .agent/subagents mentioned in passing.\n")

    assert subagent_refs_in_skill(skill_md) == set()


def test_subagent_refs_skips_private_skills(tmp_path: Path) -> None:
    skills_dir = tmp_path / "skills"

    public = skills_dir / "public.skill"
    public.mkdir(parents=True)
    (public / "SKILL.md").write_text(".agent/subagents/_sub.rl.public.md\n")

    private = skills_dir / "private.skill"
    private.mkdir(parents=True)
    (private / "SKILL.md").write_text(".agent/subagents/_sub.rl.private.md\n")
    (private / ".private").touch()

    refs = subagent_refs_in_skills_dir(skills_dir)
    assert refs == {"_sub.rl.public.md"}


def test_missing_subagents_finds_absent_definitions(tmp_path: Path) -> None:
    skills_dir = tmp_path / "skills"
    skill = skills_dir / "my.skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(".agent/subagents/_sub.rl.foo.md\n.agent/subagents/_sub.rl.bar.md\n")

    subagents_dir = tmp_path / "subagents"
    subagents_dir.mkdir()
    (subagents_dir / "_sub.rl.foo.md").write_text("exists\n")

    assert missing_subagents(skills_dir, subagents_dir) == ["_sub.rl.bar.md"]


def test_missing_subagents_returns_empty_when_all_present(tmp_path: Path) -> None:
    skills_dir = tmp_path / "skills"
    skill = skills_dir / "my.skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(".agent/subagents/_sub.rl.foo.md\n")

    subagents_dir = tmp_path / "subagents"
    subagents_dir.mkdir()
    (subagents_dir / "_sub.rl.foo.md").write_text("exists\n")

    assert missing_subagents(skills_dir, subagents_dir) == []


def test_check_installed_fails_when_subagent_refs_missing(tmp_path: Path) -> None:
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

    skill = cogents_root / "skills" / "my.skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text(".agent/subagents/_sub.rl.missing.md\n")
    (cogents_root / "subagents" / "example.md").write_text("# Example\n")
    (cogents_root / "prompts" / "example.md").write_text("# Example\n")

    setup = CogentsSetup()
    setup.repo_root = repo_root

    assert not setup.check_installed()
