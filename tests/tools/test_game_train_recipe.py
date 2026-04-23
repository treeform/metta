import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from cogames.standalone_games import STANDALONE_GAMES
from metta.games.games import make_game
from metta.rl.curriculum import Curriculum
from recipes.game import amongcog, cogsguard, diplomacog, hungercog, overcogged, tribal_village, werecog


def test_diplomacog_play_forwards_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_import_module(name: str):
        assert name == "diplomacog.recipe"
        return SimpleNamespace(play=lambda **kwargs: captured.update(kwargs) or sentinel)

    monkeypatch.setattr(diplomacog.importlib, "import_module", fake_import_module)

    result = diplomacog.play(num_agents=8, max_steps=120, variants=["discussion_sessions"])

    assert result is sentinel
    assert captured == {
        "policy_uri": None,
        "num_agents": 8,
        "cogs": None,
        "max_steps": 120,
        "variants": ["discussion_sessions"],
        "autostart": True,
    }


def test_tribal_village_play_delegates_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_run(cmd, cwd, check, stdout=None):
        captured["cmd"] = cmd
        captured["cwd"] = cwd
        captured["check"] = check
        captured["stdout"] = stdout
        return SimpleNamespace(returncode=0)

    tmp_path = Path("/tmp/metta-tribal-village")
    monkeypatch.setattr(tribal_village, "get_repo_root", lambda: tmp_path)
    monkeypatch.setattr(tribal_village.subprocess, "run", fake_run)

    tool = tribal_village.play()
    tool.max_steps = 77
    tool.steps = 5

    assert tool.invoke({}) == 0
    assert captured == {
        "cmd": [
            "uv",
            "run",
            "--project",
            str(tmp_path),
            "--extra",
            "tribal-village",
            "tribal-village",
            "play",
            "--render",
            "ansi",
            "--steps",
            "5",
            "--random-actions",
            "--max-steps",
            "77",
        ],
        "cwd": tmp_path,
        "check": True,
        "stdout": subprocess.DEVNULL,
    }


def test_amongcog_play_forwards_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_import_module(name: str):
        assert name == "amongcog.recipe"
        return SimpleNamespace(play=lambda **kwargs: captured.update(kwargs) or sentinel)

    monkeypatch.setattr(amongcog, "import_module", fake_import_module)

    result = amongcog.play(num_agents=10, max_steps=222)

    assert result is sentinel
    assert captured == {
        "policy_uri": None,
        "num_agents": 10,
        "cogs": None,
        "max_steps": 222,
        "variants": None,
        "autostart": True,
    }


class _FakeTournamentGame:
    def __init__(self, num_agents: int):
        self.num_agents = num_agents

    def generate(self, seed: int):
        assert seed == 0
        return make_game("territories", num_agents=self.num_agents, max_steps=10_000)


def _patch_tournament_game(
    monkeypatch: pytest.MonkeyPatch,
    game_name: str = "cogsguard_8agents",
    num_agents: int = 8,
) -> None:
    monkeypatch.setattr(
        cogsguard,
        "_resolve_tournament_game",
        lambda name: _FakeTournamentGame(num_agents) if name == game_name else None,
    )


def test_cogsguard_train_builds_env_from_tournament_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    tool = cogsguard.train(env_name="cogsguard_8agents", max_steps=321)
    env_cfg = Curriculum(tool.training_env.curriculum).get_task().config

    assert env_cfg.game.max_steps == 321
    assert tool.evaluator.simulations[0].suite == "cogsguard_8agents"


def test_cogsguard_play_builds_env_from_tournament_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    tool = cogsguard.play(env_name="cogsguard_8agents", max_steps=222)
    assert tool.sim.suite == "cogsguard_8agents"
    assert tool.max_steps == 222


def test_cogsguard_rejects_variant_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    with pytest.raises(ValueError, match="does not support variants overrides"):
        cogsguard.train(env_name="cogsguard_8agents", variants=["no_clips"])


def test_cogsguard_rejects_mismatched_cogs(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    with pytest.raises(ValueError, match="fixed num_agents=8"):
        cogsguard.train(env_name="cogsguard_8agents", cogs=4)


def test_cogsguard_recipe_defaults_to_canonical_env_name(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    tool = cogsguard.train(max_steps=123)
    env_cfg = Curriculum(tool.training_env.curriculum).get_task().config

    assert env_cfg.game.max_steps == 123
    assert tool.evaluator.simulations[0].suite == "cogsguard_8agents"


def test_werecog_play_forwards_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_import_module(name: str):
        assert name == "werecog.recipe"
        return SimpleNamespace(play=lambda **kwargs: captured.update(kwargs) or sentinel)

    monkeypatch.setattr(werecog, "import_module", fake_import_module)

    result = werecog.play(num_agents=8, max_steps=120)

    assert result is sentinel
    assert captured == {
        "policy_uri": None,
        "num_agents": 8,
        "cogs": None,
        "max_steps": 120,
        "variants": None,
        "autostart": True,
    }


def test_hungercog_play_forwards_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_import_module(name: str):
        assert name == "hungercog.recipe"
        return SimpleNamespace(play=lambda **kwargs: captured.update(kwargs) or sentinel)

    monkeypatch.setattr(hungercog.importlib, "import_module", fake_import_module)

    result = hungercog.play(num_agents=8, max_steps=120, variants="full")

    assert result is sentinel
    assert captured == {
        "policy_uri": None,
        "num_agents": 8,
        "cogs": None,
        "max_steps": 120,
        "variants": "full",
        "render": "none",
        "autostart": True,
    }


def test_hungercog_train_forwards_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_import_module(name: str):
        assert name == "hungercog.recipe"
        return SimpleNamespace(train=lambda **kwargs: captured.update(kwargs) or sentinel)

    monkeypatch.setattr(hungercog.importlib, "import_module", fake_import_module)

    result = hungercog.train(cogs=4, max_steps=120, variants=["full"])

    assert result is sentinel
    assert captured == {
        "num_agents": None,
        "cogs": 4,
        "max_steps": 120,
        "variants": ["full"],
    }


def test_overcogged_play_forwards_to_standalone_recipe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_import_module(name: str):
        assert name == "overcogged.recipe"
        return SimpleNamespace(play=lambda **kwargs: captured.update(kwargs) or sentinel)

    monkeypatch.setattr(overcogged.importlib, "import_module", fake_import_module)

    result = overcogged.play(num_agents=4, max_steps=120)

    assert result is sentinel
    assert captured == {
        "policy_uri": None,
        "num_agents": 4,
        "cogs": None,
        "max_steps": 120,
        "variants": None,
        "autostart": True,
        "render": None,
    }


def test_each_standalone_game_has_a_canonical_metta_play_bridge() -> None:
    for game_name in STANDALONE_GAMES:
        recipe_module_name = game_name.replace("-", "_")
        recipe_module = __import__(f"recipes.game.{recipe_module_name}", fromlist=["play"])
        assert callable(getattr(recipe_module, "play", None)), game_name
