import os
import subprocess
from pathlib import Path

import pytest

from metta.setup.cogents_sync import (
    build_skill_catalog,
    drifted_skill_names,
    duplicate_skill_names,
    empty_cogents_paths,
    missing_cogents_paths,
    missing_subagents,
    runtime_skill_source_roots,
    skill_catalog_dir,
    skill_source_roots,
    subagent_refs_in_skill,
    subagent_refs_in_skills_dir,
)
from metta.setup.components.cogents import COGENTS_SYMLINKS, SKILL_SYMLINKS, CogentsSetup

pytestmark = pytest.mark.setup


def _link(path: Path, target: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target)


def test_cogents_symlinks_include_codex_resources() -> None:
    assert ".codex/skills" in SKILL_SYMLINKS
    assert COGENTS_SYMLINKS[".codex/agents"] == "subagents"
    assert COGENTS_SYMLINKS[".codex/resources"] == "prompts"


def test_missing_cogents_paths_reports_missing_directories(tmp_path: Path) -> None:
    (tmp_path / "skills").mkdir()

    assert missing_cogents_paths(tmp_path) == ["subagents", "prompts"]


def test_empty_cogents_paths_reports_directory_only_checkout(tmp_path: Path) -> None:
    for path_name in ("skills", "subagents", "prompts"):
        (tmp_path / path_name).mkdir(parents=True)

    assert empty_cogents_paths(tmp_path) == ["skills", "subagents", "prompts"]


def test_duplicate_skill_names_finds_cross_repo_collisions(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"
    local_skill = repo_root / "skills" / "shared-name"
    shared_skill = cogents_root / "skills" / "shared-name"
    local_skill.mkdir(parents=True)
    shared_skill.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text("# Local\n")
    (shared_skill / "SKILL.md").write_text("# Shared\n")

    duplicates = duplicate_skill_names(skill_source_roots(repo_root, cogents_root))

    assert set(duplicates) == {"shared-name"}
    assert set(duplicates["shared-name"]) == {local_skill, shared_skill}


def test_drifted_skill_names_ignores_identical_duplicates(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"
    local_skill = repo_root / "skills" / "shared-name"
    shared_skill = cogents_root / "skills" / "shared-name"
    local_skill.mkdir(parents=True)
    shared_skill.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text("# Shared\n", encoding="utf-8")
    (shared_skill / "SKILL.md").write_text("# Shared\n", encoding="utf-8")

    assert drifted_skill_names(skill_source_roots(repo_root, cogents_root)) == {}


def test_drifted_skill_names_flags_different_duplicates(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"
    local_skill = repo_root / "skills" / "shared-name"
    shared_skill = cogents_root / "skills" / "shared-name"
    local_skill.mkdir(parents=True)
    shared_skill.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text("# Local\n", encoding="utf-8")
    (shared_skill / "SKILL.md").write_text("# Shared\n", encoding="utf-8")

    drifted = drifted_skill_names(skill_source_roots(repo_root, cogents_root))

    assert set(drifted) == {"shared-name"}
    assert set(drifted["shared-name"]) == {local_skill, shared_skill}


def test_skill_source_roots_excludes_legacy_cogent_mind_skills(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"
    (repo_root / "skills").mkdir(parents=True)
    (cogents_root / "skills").mkdir(parents=True)
    legacy_skills = cogents_root / "src" / "mind" / "skills"
    legacy_skills.mkdir(parents=True)

    assert skill_source_roots(repo_root, cogents_root) == (
        repo_root / "skills",
        cogents_root / "skills",
    )


def test_runtime_skill_source_roots_includes_legacy_cogent_mind_skills(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"
    (repo_root / "skills").mkdir(parents=True)
    (cogents_root / "skills").mkdir(parents=True)
    legacy_skills = cogents_root / "src" / "mind" / "skills"
    legacy_skills.mkdir(parents=True)

    assert runtime_skill_source_roots(repo_root, cogents_root) == (
        repo_root / "skills",
        cogents_root / "skills",
        legacy_skills,
    )


def test_build_skill_catalog_prefers_local_then_shared_skills(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"
    local_skill = repo_root / "skills" / "shared-name"
    shared_duplicate = cogents_root / "skills" / "shared-name"
    shared_unique = cogents_root / "skills" / "shared-only"
    legacy_duplicate = cogents_root / "src" / "mind" / "skills" / "shared-name"
    legacy_unique = cogents_root / "src" / "mind" / "skills" / "legacy-only"
    for skill_dir in (local_skill, shared_duplicate, shared_unique, legacy_duplicate, legacy_unique):
        skill_dir.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text("# Local\n")
    (shared_duplicate / "SKILL.md").write_text("# Shared duplicate\n")
    (shared_unique / "SKILL.md").write_text("# Shared unique\n")
    (legacy_duplicate / "SKILL.md").write_text("# Legacy duplicate\n")
    (legacy_unique / "SKILL.md").write_text("# Legacy unique\n")

    catalog_dir = skill_catalog_dir(repo_root)
    build_skill_catalog(skill_source_roots(repo_root, cogents_root), catalog_dir)

    assert (catalog_dir / "shared-name").is_symlink()
    assert (catalog_dir / "shared-name").resolve() == local_skill.resolve()
    assert (catalog_dir / "shared-only").is_symlink()
    assert (catalog_dir / "shared-only").resolve() == shared_unique.resolve()
    assert not (catalog_dir / "legacy-only").exists()


def test_skills_sync_follows_symlinked_skill_dirs(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    source_skill = tmp_path / "source-skills" / "symlinked-skill"
    source_skill.mkdir(parents=True)
    (source_skill / "SKILL.md").write_text("# Example\n", encoding="utf-8")

    catalog_dir = tmp_path / "catalog"
    catalog_dir.mkdir()
    (catalog_dir / "symlinked-skill").symlink_to(source_skill, target_is_directory=True)

    sync_root = tmp_path / "synced"
    env = {
        **os.environ,
        "CLAUDE_SKILLS_DIR": str(sync_root / "claude-skills"),
        "CODEX_SKILLS_DIR": str(sync_root / "codex-skills"),
        "CLAUDE_AGENTS_DIR": str(sync_root / "claude-agents"),
        "CODEX_AGENTS_DIR": str(sync_root / "codex-agents"),
    }
    subprocess.run(
        ["bash", "scripts/skills-sync.sh", "--force", str(catalog_dir)],
        cwd=repo_root,
        env=env,
        check=True,
    )

    assert (sync_root / "claude-skills" / "symlinked-skill").is_symlink()
    assert (sync_root / "claude-skills" / "symlinked-skill").resolve() == source_skill.resolve()
    assert (sync_root / "codex-skills" / "symlinked-skill").is_symlink()
    assert (sync_root / "codex-skills" / "symlinked-skill").resolve() == source_skill.resolve()


def test_skills_sync_defaults_to_repo_local_skills(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)

    local_skill = repo_root / "skills" / "local-only"
    local_skill.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text("# Local\n", encoding="utf-8")

    catalog_skill = repo_root / ".local" / "skills-catalog" / "catalog-only"
    catalog_skill.mkdir(parents=True)
    (catalog_skill / "SKILL.md").write_text("# Catalog\n", encoding="utf-8")

    setup_script = repo_root / "scripts" / "setup-cogents.sh"
    setup_script.parent.mkdir(parents=True)
    setup_script.write_text("#!/bin/bash\nset -euo pipefail\n", encoding="utf-8")
    setup_script.chmod(0o755)

    sync_root = tmp_path / "synced"
    env = {
        **os.environ,
        "CLAUDE_SKILLS_DIR": str(sync_root / "claude-skills"),
        "CODEX_SKILLS_DIR": str(sync_root / "codex-skills"),
        "CLAUDE_AGENTS_DIR": str(sync_root / "claude-agents"),
        "CODEX_AGENTS_DIR": str(sync_root / "codex-agents"),
    }
    subprocess.run(
        ["bash", str(Path(__file__).resolve().parents[2] / "scripts" / "skills-sync.sh"), "--force"],
        cwd=repo_root,
        env=env,
        check=True,
    )

    assert (sync_root / "claude-skills" / "local-only").is_symlink()
    assert (sync_root / "claude-skills" / "local-only").resolve() == local_skill.resolve()
    assert (sync_root / "codex-skills" / "local-only").is_symlink()
    assert (sync_root / "codex-skills" / "local-only").resolve() == local_skill.resolve()
    assert not (sync_root / "claude-skills" / "catalog-only").exists()
    assert not (sync_root / "codex-skills" / "catalog-only").exists()


def test_cogents_setup_check_installed_requires_checkout_layout(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    cogents_root = tmp_path / "cogents"
    (cogents_root / ".git").mkdir(parents=True)
    for path_name in ("skills", "subagents", "prompts"):
        (cogents_root / path_name).mkdir()

    catalog_dir = skill_catalog_dir(repo_root)
    catalog_dir.parent.mkdir(parents=True, exist_ok=True)
    catalog_dir.mkdir()
    for link_rel in SKILL_SYMLINKS:
        _link(repo_root / link_rel, catalog_dir)
    for link_rel, target_subdir in COGENTS_SYMLINKS.items():
        _link(repo_root / link_rel, cogents_root / target_subdir)

    setup = CogentsSetup()
    setup.repo_root = repo_root

    assert not setup.check_installed()

    local_skill = repo_root / "skills" / "local-only"
    local_skill.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text("# Local\n", encoding="utf-8")
    shared_skill = cogents_root / "skills" / "shared-only"
    shared_skill.mkdir()
    (shared_skill / "SKILL.md").write_text("# Shared\n", encoding="utf-8")
    (cogents_root / "subagents" / "example.md").write_text("# Example\n", encoding="utf-8")
    (cogents_root / "prompts" / "example.md").write_text("# Example\n", encoding="utf-8")
    build_skill_catalog(skill_source_roots(repo_root, cogents_root), catalog_dir)

    assert not setup.check_installed()

    for link_rel in (".claude/skills", ".codex/skills"):
        (repo_root / link_rel).unlink()
        _link(repo_root / link_rel, repo_root / "skills")

    assert setup.check_installed()

    (cogents_root / "prompts" / "example.md").unlink()
    (cogents_root / "prompts").rmdir()

    assert not setup.check_installed()


def test_cogents_setup_check_installed_allows_shadowed_skill_names(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    cogents_root = tmp_path / "cogents"
    (cogents_root / ".git").mkdir(parents=True)
    for path_name in ("skills", "subagents", "prompts"):
        (cogents_root / path_name).mkdir()

    duplicate_name = "duplicate-skill"
    local_skill = repo_root / "skills" / duplicate_name
    shared_skill = cogents_root / "skills" / duplicate_name
    local_skill.mkdir(parents=True)
    shared_skill.mkdir()
    (local_skill / "SKILL.md").write_text("# Local\n", encoding="utf-8")
    (shared_skill / "SKILL.md").write_text("# Shared\n", encoding="utf-8")
    (cogents_root / "subagents" / "example.md").write_text("# Example\n", encoding="utf-8")
    (cogents_root / "prompts" / "example.md").write_text("# Example\n", encoding="utf-8")

    catalog_dir = skill_catalog_dir(repo_root)
    catalog_dir.parent.mkdir(parents=True, exist_ok=True)
    catalog_dir.mkdir()
    for link_rel in (".claude/skills", ".codex/skills"):
        _link(repo_root / link_rel, repo_root / "skills")
    _link(repo_root / ".cursor/skills", catalog_dir)
    for link_rel, target_subdir in COGENTS_SYMLINKS.items():
        _link(repo_root / link_rel, cogents_root / target_subdir)

    setup = CogentsSetup()
    setup.repo_root = repo_root

    build_skill_catalog(skill_source_roots(repo_root, cogents_root), catalog_dir)

    assert setup.check_installed()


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


def test_missing_subagents_finds_absent_definitions_across_skill_roots(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cogents_root = tmp_path / "cogents"

    local_skill = repo_root / "skills" / "local-skill"
    shared_skill = cogents_root / "skills" / "shared-skill"
    local_skill.mkdir(parents=True)
    shared_skill.mkdir(parents=True)
    (local_skill / "SKILL.md").write_text(".agent/subagents/_sub.rl.foo.md\n")
    (shared_skill / "SKILL.md").write_text(".agent/subagents/_sub.rl.bar.md\n")

    subagents_dir = tmp_path / "subagents"
    subagents_dir.mkdir()
    (subagents_dir / "_sub.rl.foo.md").write_text("exists\n")

    assert missing_subagents(skill_source_roots(repo_root, cogents_root), subagents_dir) == ["_sub.rl.bar.md"]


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

    skill = repo_root / "skills" / "my.skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(".agent/subagents/_sub.rl.missing.md\n")
    (cogents_root / "subagents" / "example.md").write_text("# Example\n")
    (cogents_root / "prompts" / "example.md").write_text("# Example\n")

    catalog_dir = skill_catalog_dir(repo_root)
    build_skill_catalog(skill_source_roots(repo_root, cogents_root), catalog_dir)
    for link_rel in (".claude/skills", ".codex/skills"):
        _link(repo_root / link_rel, repo_root / "skills")
    _link(repo_root / ".cursor/skills", catalog_dir)
    for link_rel, target_subdir in COGENTS_SYMLINKS.items():
        _link(repo_root / link_rel, cogents_root / target_subdir)

    setup = CogentsSetup()
    setup.repo_root = repo_root

    assert not setup.check_installed()
