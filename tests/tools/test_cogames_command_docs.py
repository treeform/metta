from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

ACTIVE_COGAMES_DOCS = (
    "cogames-agents/docs/creating-scripted-agents.md",
    "cogames-agents/docs/leaderboard-submission-process.md",
    "cogames-agents/docs/metta-cogames-overview.md",
    "cogames-agents/docs/training-and-submission-guide.md",
    "cogames-agents/tutorials/cogsguard_make_policy.ipynb",
    "cogames-agents/tutorials/cogsguard_make_policy.md",
    "cogames-agents/tutorials/cogsguard_make_policy.py",
    "cogames-rl-researcher/README.md",
    "cogames-rl-researcher/prompts/run-experienced-workflow.md",
    "cogames-rl-researcher/prompts/run-neophyte-workflow.md",
    "docs/mps_multiprocessing_debug.md",
    "packages/cogames/README.ipynb",
    "packages/cogames/README.md",
    "packages/cogames/README.py",
    "skills/cg.play/SKILL.md",
    "skills/cg.submit/SKILL.md",
    "skills/cg.test/SKILL.md",
    "skills/t.checkpoint-smoke/SKILL.md",
)

COGAMES_COMMAND_DOCS = ACTIVE_COGAMES_DOCS + ("skills/tr.cogames-command/SKILL.md",)

NONCANONICAL_MISSION_IDS = (
    "cogsguard_arena.basic",
    "cogsguard_machina_1.basic",
)

NONCANONICAL_COMMAND_SNIPPETS = (
    "cogames missions",
    "cogames play cogsguard",
    "cogames play -m cogsguard",
    "cogames play --mission cogsguard",
    "--mission recipes.experiment.cogsguard.play",
    "energy_starved",
)


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text()


def _cogames_command_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if "cogames" in line or "energy_starved" in line]


def test_active_cogames_docs_use_canonical_mission_ids() -> None:
    noncanonical_locations = [
        f"{path}: {mission_id}"
        for path in ACTIVE_COGAMES_DOCS
        for mission_id in NONCANONICAL_MISSION_IDS
        if mission_id in _read(path)
    ]

    assert noncanonical_locations == []


def test_cogames_command_examples_use_canonical_forms() -> None:
    noncanonical_locations = [
        f"{path}: {line}"
        for path in COGAMES_COMMAND_DOCS
        for line in _cogames_command_lines(_read(path))
        for snippet in NONCANONICAL_COMMAND_SNIPPETS
        if snippet in line
    ]

    assert noncanonical_locations == []


def test_cogames_command_skill_names_cogsguard_missions() -> None:
    skill = _read("skills/tr.cogames-command/SKILL.md")

    assert "cogsguard` is the default game" in skill
    assert "Use `arena`" in skill
    assert "uv run cogames play -m machina_1" in skill
