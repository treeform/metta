from __future__ import annotations

import os
import re
import shutil
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from typing import Iterable

_REQUIRED_COGENTS_PATHS = ("skills", "subagents", "prompts")
_DISCOVERABLE_SUFFIXES = {
    "skills": ".md",
    "subagents": ".md",
    "prompts": ".md",
}
_SUBAGENT_REF_PATTERN = re.compile(r"\.agent/subagents/(_sub\.[A-Za-z0-9_.-]+\.md)")
_LOCAL_SKILL_CATALOG = Path(".local/skills-catalog")


def missing_cogents_paths(cogents_dir: Path) -> list[str]:
    return [path_name for path_name in _REQUIRED_COGENTS_PATHS if not (cogents_dir / path_name).is_dir()]


def empty_cogents_paths(cogents_dir: Path) -> list[str]:
    empty_paths: list[str] = []
    for path_name in _REQUIRED_COGENTS_PATHS:
        root = cogents_dir / path_name
        if not root.is_dir():
            continue
        suffix = _DISCOVERABLE_SUFFIXES[path_name]
        has_discoverable_content = any(
            candidate.is_file() and candidate.suffix == suffix and candidate.name != "README.md"
            for candidate in root.rglob("*")
        )
        if not has_discoverable_content:
            empty_paths.append(path_name)
    return empty_paths


def subagent_refs_in_skill(skill_md: Path) -> set[str]:
    """Extract .agent/subagents/ filenames referenced in a SKILL.md."""
    return set(_SUBAGENT_REF_PATTERN.findall(skill_md.read_text()))


def subagent_refs_in_skills_dir(skills_dir: Path) -> set[str]:
    """Collect all subagent filenames referenced across every discoverable skill."""
    refs: set[str] = set()
    if not skills_dir.is_dir():
        return refs
    for skill_md in skills_dir.rglob("SKILL.md"):
        if (skill_md.parent / ".private").exists():
            continue
        refs |= subagent_refs_in_skill(skill_md)
    return refs


def _normalize_skill_roots(skill_roots: Path | Iterable[Path]) -> tuple[Path, ...]:
    if isinstance(skill_roots, Path):
        return (skill_roots,)
    return tuple(skill_roots)


def skill_source_roots(repo_root: Path, cogents_dir: Path) -> tuple[Path, ...]:
    # Precedence is left-to-right: repo-local metta skills override shared cogents skills.
    # Legacy/runtime markdown skills under cogents/src/mind/skills are intentionally
    # not part of the user-facing catalog.
    roots = [
        repo_root / "skills",
        cogents_dir / "skills",
    ]
    return tuple(root for root in roots if root.is_dir())


def runtime_skill_source_roots(repo_root: Path, cogents_dir: Path) -> tuple[Path, ...]:
    roots = [
        *skill_source_roots(repo_root, cogents_dir),
        cogents_dir / "src" / "mind" / "skills",
    ]
    return tuple(root for root in roots if root.is_dir())


def skill_catalog_dir(repo_root: Path) -> Path:
    return repo_root / _LOCAL_SKILL_CATALOG


def discover_skill_dirs(skills_dir: Path) -> tuple[Path, ...]:
    if not skills_dir.is_dir():
        return ()
    return tuple(
        sorted(
            (
                skill_md.parent
                for skill_md in skills_dir.rglob("SKILL.md")
                if not (skill_md.parent / ".private").exists()
            ),
            key=str,
        )
    )


def duplicate_skill_names(skill_roots: Path | Iterable[Path]) -> dict[str, list[Path]]:
    duplicates: dict[str, list[Path]] = {}
    by_name: dict[str, list[Path]] = defaultdict(list)
    for skills_dir in _normalize_skill_roots(skill_roots):
        for skill_dir in discover_skill_dirs(skills_dir):
            by_name[skill_dir.name].append(skill_dir)
    for skill_name, paths in by_name.items():
        if len(paths) > 1:
            duplicates[skill_name] = sorted(paths, key=str)
    return duplicates


def format_duplicate_skill_names(duplicates: dict[str, list[Path]]) -> str:
    return ", ".join(
        f"{skill_name} ({'; '.join(str(path) for path in paths)})" for skill_name, paths in sorted(duplicates.items())
    )


def summarize_skill_names(skill_names: Iterable[str], *, max_names: int = 12) -> str:
    names = sorted(skill_names)
    if not names:
        return ""
    if len(names) <= max_names:
        return ", ".join(names)
    remaining = len(names) - max_names
    return f"{', '.join(names[:max_names])}, ... (+{remaining} more)"


def _skill_dir_signature(skill_dir: Path) -> tuple[tuple[str, str], ...]:
    signature: list[tuple[str, str]] = []
    for path in sorted(candidate for candidate in skill_dir.rglob("*") if candidate.is_file()):
        relative_path = str(path.relative_to(skill_dir))
        digest = sha256(path.read_bytes()).hexdigest()
        signature.append((relative_path, digest))
    return tuple(signature)


def drifted_skill_names(skill_roots: Path | Iterable[Path]) -> dict[str, list[Path]]:
    drifted: dict[str, list[Path]] = {}
    for skill_name, paths in duplicate_skill_names(skill_roots).items():
        signatures = {_skill_dir_signature(path) for path in paths}
        if len(signatures) > 1:
            drifted[skill_name] = paths
    return drifted


def merged_skill_dirs(skill_roots: Path | Iterable[Path]) -> dict[str, Path]:
    merged: dict[str, Path] = {}
    for skills_dir in _normalize_skill_roots(skill_roots):
        for skill_dir in discover_skill_dirs(skills_dir):
            merged.setdefault(skill_dir.name, skill_dir)
    return merged


def build_skill_catalog(skill_roots: Path | Iterable[Path], catalog_dir: Path) -> dict[str, Path]:
    merged = merged_skill_dirs(skill_roots)
    if catalog_dir.is_symlink() or catalog_dir.is_file():
        catalog_dir.unlink()
    elif catalog_dir.exists():
        shutil.rmtree(catalog_dir)
    catalog_dir.mkdir(parents=True, exist_ok=True)

    for skill_name, source_dir in sorted(merged.items()):
        link = catalog_dir / skill_name
        relative_target = Path(os.path.relpath(source_dir, link.parent))
        link.symlink_to(relative_target, target_is_directory=True)
    return merged


def checkout_layout_problems(repo_root: Path, cogents_dir: Path) -> list[str]:
    problems: list[str] = []
    missing = missing_cogents_paths(cogents_dir)
    empty = empty_cogents_paths(cogents_dir)
    if missing:
        problems.append(f"missing required shared directories: {', '.join(missing)}")
    if empty:
        problems.append(f"missing discoverable shared content in: {', '.join(empty)}")

    skill_roots = skill_source_roots(repo_root, cogents_dir)
    bad_agents = missing_subagents(skill_roots, cogents_dir / "subagents")
    if bad_agents:
        problems.append(f"skills reference missing subagent definitions: {', '.join(bad_agents)}")
    return problems


def missing_subagents(skill_roots: Path | Iterable[Path], subagents_dir: Path) -> list[str]:
    """Return subagent filenames referenced by skills but absent from subagents_dir."""
    refs: set[str] = set()
    for skills_dir in _normalize_skill_roots(skill_roots):
        refs |= subagent_refs_in_skills_dir(skills_dir)
    return sorted(ref for ref in refs if not (subagents_dir / ref).is_file())
