from pathlib import Path

import pytest
import yaml

from metta.common.util.fs import get_repo_root

pytestmark = pytest.mark.setup


def _load_frontmatter(skill_path: Path) -> dict[str, object]:
    text = skill_path.read_text(encoding="utf-8")

    assert text.startswith("---\n"), f"{skill_path} is missing frontmatter start"
    frontmatter, sep, _ = text[4:].partition("\n---\n")
    assert sep, f"{skill_path} is missing frontmatter end"

    data = yaml.safe_load(frontmatter)
    assert isinstance(data, dict), f"{skill_path} frontmatter must be a mapping"

    return data


def test_repo_skill_frontmatter_name_and_description_are_strings() -> None:
    skills_dir = get_repo_root() / "skills"

    for skill_path in sorted(skills_dir.glob("*/SKILL.md")):
        data = _load_frontmatter(skill_path)

        assert isinstance(data.get("name"), str), f"{skill_path} frontmatter name must be a string"
        assert isinstance(data.get("description"), str), f"{skill_path} frontmatter description must be a string"
