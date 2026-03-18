from __future__ import annotations

import re
from pathlib import Path

_REQUIRED_COGENTS_PATHS = ("skills", "subagents", "prompts")
_DISCOVERABLE_SUFFIXES = {
    "skills": ".md",
    "subagents": ".md",
    "prompts": ".md",
}
_SUBAGENT_REF_PATTERN = re.compile(r"\.agent/subagents/(_sub\.[A-Za-z0-9_.-]+\.md)")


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
    for skill_md in skills_dir.rglob("SKILL.md"):
        if (skill_md.parent / ".private").exists():
            continue
        refs |= subagent_refs_in_skill(skill_md)
    return refs


def missing_subagents(skills_dir: Path, subagents_dir: Path) -> list[str]:
    """Return subagent filenames referenced by skills but absent from subagents_dir."""
    refs = subagent_refs_in_skills_dir(skills_dir)
    return sorted(ref for ref in refs if not (subagents_dir / ref).is_file())
