from pathlib import Path

_REQUIRED_COGENTS_PATHS = ("skills", "subagents", "prompts")
_DISCOVERABLE_SUFFIXES = {
    "skills": ".md",
    "subagents": ".md",
    "prompts": ".md",
}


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
