from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from metta.setup import metta_cli
from metta.setup.metta_cli import app

pytestmark = pytest.mark.setup

runner = CliRunner(mix_stderr=False)


def _invoke_cli(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    resolved_recipes: set[str] | None = None,
) -> tuple[object, list[dict[str, object]]]:
    calls: list[dict[str, object]] = []
    resolved = resolved_recipes or set()
    resolved_modules = {path.rsplit(".", 1)[0] for path in resolved}

    def fake_run(cmd, cwd, check):
        calls.append({"cmd": cmd, "cwd": cwd, "check": check})
        return None

    def fake_get(name: str):
        normalized = name.replace("-", "_")
        for module_name in resolved_modules:
            if module_name.rsplit(".", 1)[-1] != normalized:
                continue
            return SimpleNamespace(
                module_name=module_name,
                get_tool_maker=lambda tool_name, module_name=module_name: object()
                if f"{module_name}.{tool_name}" in resolved
                else None,
            )
        return None

    monkeypatch.setattr(metta_cli, "get_repo_root", lambda: tmp_path)
    monkeypatch.setattr(metta_cli.subprocess, "run", fake_run)
    monkeypatch.setattr(metta_cli.recipe_registry, "get", fake_get)
    return runner.invoke(app, argv), calls


@pytest.mark.parametrize(
    ("argv", "resolved_recipe", "expected_args"),
    [
        (
            ["train", "cogsguard", "trainer.total_timesteps=12345"],
            "recipes.game.cogsguard.train",
            ["recipes.game.cogsguard.train", "trainer.total_timesteps=12345"],
        ),
        (
            ["train", "game.cogsguard", "trainer.total_timesteps=12345"],
            "recipes.game.cogsguard.train",
            ["recipes.game.cogsguard.train", "trainer.total_timesteps=12345"],
        ),
        (
            ["play", "game.cogsguard", "max_steps=123"],
            "recipes.game.cogsguard.play",
            ["recipes.game.cogsguard.play", "max_steps=123"],
        ),
        (
            ["play", "overcogged", "max_steps=123"],
            "recipes.game.overcogged.play",
            ["recipes.game.overcogged.play", "max_steps=123"],
        ),
        (
            ["play", "hungercog", "max_steps=123"],
            "recipes.game.hungercog.play",
            ["recipes.game.hungercog.play", "max_steps=123"],
        ),
        (
            ["train", "hungercog", "trainer.total_timesteps=12345"],
            "recipes.game.hungercog.train",
            ["recipes.game.hungercog.train", "trainer.total_timesteps=12345"],
        ),
        (
            ["play", "tribal_village", "max_steps=123"],
            "recipes.game.tribal_village.play",
            ["recipes.game.tribal_village.play", "max_steps=123"],
        ),
        (
            ["play", "tribal-village", "max_steps=123"],
            "recipes.game.tribal_village.play",
            ["recipes.game.tribal_village.play", "max_steps=123"],
        ),
        (
            ["play", "amongcog", "max_steps=123"],
            "recipes.game.amongcog.play",
            ["recipes.game.amongcog.play", "max_steps=123"],
        ),
    ],
)
def test_game_commands_route_to_expected_recipe(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    resolved_recipe: str,
    expected_args: list[str],
) -> None:
    result, calls = _invoke_cli(monkeypatch, tmp_path, argv, {resolved_recipe})

    assert result.exit_code == 0
    assert calls == [
        {
            "cmd": [metta_cli.sys.executable, str(tmp_path / "tools" / "run.py"), *expected_args],
            "cwd": tmp_path,
            "check": True,
        }
    ]


@pytest.mark.parametrize(
    ("argv", "error_message"),
    [
        (["train", "not_a_real_game"], "Unknown game 'not_a_real_game'"),
        (["train", "cogsguard_8agents"], "Unknown game 'cogsguard_8agents'"),
        (["play", "cogsguard_8agents"], "Unknown game 'cogsguard_8agents'"),
    ],
)
def test_unknown_game_commands_fail_fast(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    error_message: str,
) -> None:
    result, calls = _invoke_cli(monkeypatch, tmp_path, argv)

    assert result.exit_code == 2
    assert not calls
    assert error_message in result.stderr
