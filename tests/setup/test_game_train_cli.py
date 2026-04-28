from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from metta.setup import metta_cli
from metta.setup.metta_cli import app

pytestmark = pytest.mark.setup

runner = CliRunner(mix_stderr=False)
REPO_ROOT = Path("/tmp/repo")


def _invoke_cli(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    resolved_recipes: set[str] | None = None,
    recipe_optional_extras: dict[str, str] | None = None,
) -> tuple[object, list[dict[str, object]]]:
    calls: list[dict[str, object]] = []
    resolved = resolved_recipes or set()
    resolved_modules = {path.rsplit(".", 1)[0] for path in resolved}
    optional_extras = recipe_optional_extras or {}

    def fake_run(cmd, cwd, check):
        calls.append({"cmd": cmd, "cwd": cwd, "check": check})
        return None

    def fake_get(name: str):
        for module_name in resolved_modules:
            if module_name.rsplit(".", 1)[-1] != name:
                continue
            module = SimpleNamespace()
            if module_name in optional_extras:
                module.OPTIONAL_EXTRA = optional_extras[module_name]
            return SimpleNamespace(
                module_name=module_name,
                module=module,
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
    ("argv", "resolved_recipe", "optional_extra", "expected_cmd"),
    [
        (
            ["train", "cogsguard", "trainer.total_timesteps=12345"],
            "recipes.game.cogsguard.train",
            None,
            [
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.cogsguard.train",
                "trainer.total_timesteps=12345",
            ],
        ),
        (
            ["train", "game.cogsguard", "trainer.total_timesteps=12345"],
            "recipes.game.cogsguard.train",
            None,
            [
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.cogsguard.train",
                "trainer.total_timesteps=12345",
            ],
        ),
        (
            ["play", "game.cogsguard", "max_steps=123"],
            "recipes.game.cogsguard.play",
            None,
            [str(REPO_ROOT / "tools" / "run.py"), "recipes.game.cogsguard.play", "max_steps=123"],
        ),
        (
            ["play", "overcogged", "max_steps=123"],
            "recipes.game.overcogged.play",
            "overcogged",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "overcogged",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.overcogged.play",
                "max_steps=123",
            ],
        ),
        (
            ["play", "hungercog", "max_steps=123"],
            "recipes.game.hungercog.play",
            "hungercog",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "hungercog",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.hungercog.play",
                "max_steps=123",
            ],
        ),
        (
            ["train", "hungercog", "trainer.total_timesteps=12345"],
            "recipes.game.hungercog.train",
            "hungercog",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "hungercog",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.hungercog.train",
                "trainer.total_timesteps=12345",
            ],
        ),
        (
            ["play", "tribalcog", "max_steps=123"],
            "recipes.game.tribalcog.play",
            None,
            [str(REPO_ROOT / "tools" / "run.py"), "recipes.game.tribalcog.play", "max_steps=123"],
        ),
        (
            ["play", "amongcogs", "max_steps=123"],
            "recipes.game.amongcogs.play",
            "amongcogs",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "amongcogs",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.amongcogs.play",
                "max_steps=123",
            ],
        ),
        (
            ["train", "amongthem", "trainer.total_timesteps=12345"],
            "recipes.game.amongthem.train",
            "bitworld",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "bitworld",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.amongthem.train",
                "trainer.total_timesteps=12345",
            ],
        ),
        (
            ["play", "amongthem", "duration=1"],
            "recipes.game.amongthem.play",
            "bitworld",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "bitworld",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.amongthem.play",
                "duration=1",
            ],
        ),
        (
            ["replay", "amongthem", "replay_path=match.bitreplay", "duration=1"],
            "recipes.game.amongthem.replay",
            "bitworld",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "bitworld",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.amongthem.replay",
                "replay_path=match.bitreplay",
                "duration=1",
            ],
        ),
        (
            ["watch", "amongthem", "duration=1"],
            "recipes.game.amongthem.watch",
            "bitworld",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "bitworld",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.amongthem.watch",
                "duration=1",
            ],
        ),
        (
            ["watch", "bitworld", "duration=1"],
            "recipes.game.bitworld.watch",
            "bitworld",
            [
                "uv",
                "run",
                "--project",
                str(REPO_ROOT),
                "--extra",
                "bitworld",
                str(REPO_ROOT / "tools" / "run.py"),
                "recipes.game.bitworld.watch",
                "duration=1",
            ],
        ),
    ],
)
def test_game_commands_route_to_expected_recipe(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    resolved_recipe: str,
    optional_extra: str | None,
    expected_cmd: list[str],
) -> None:
    tmp_path = REPO_ROOT
    resolved_module = resolved_recipe.rsplit(".", 1)[0]
    optional_extras = {resolved_module: optional_extra} if optional_extra is not None else {}
    result, calls = _invoke_cli(monkeypatch, tmp_path, argv, {resolved_recipe}, optional_extras)

    assert result.exit_code == 0
    assert calls == [
        {
            "cmd": [metta_cli.sys.executable, *expected_cmd]
            if expected_cmd[0] == str(tmp_path / "tools" / "run.py")
            else expected_cmd,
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
        (["watch", "cogsguard_8agents"], "Unknown game 'cogsguard_8agents'"),
        (["replay", "cogsguard_8agents"], "Unknown game 'cogsguard_8agents'"),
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
