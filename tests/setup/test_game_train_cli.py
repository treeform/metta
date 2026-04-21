from __future__ import annotations

from pathlib import Path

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

    def fake_run(cmd, cwd, check):
        calls.append({"cmd": cmd, "cwd": cwd, "check": check})
        return None

    monkeypatch.setattr(metta_cli, "get_repo_root", lambda: tmp_path)
    monkeypatch.setattr(metta_cli.subprocess, "run", fake_run)
    monkeypatch.setattr(
        metta_cli,
        "resolve_and_load_tool_maker",
        lambda path: object() if path in resolved else None,
    )
    return runner.invoke(app, argv), calls


@pytest.mark.parametrize(
    ("argv", "resolved_recipe", "expected_args"),
    [
        (
            ["train", "cogsguard", "trainer.total_timesteps=12345"],
            "cogsguard.train",
            ["cogsguard.train", "trainer.total_timesteps=12345"],
        ),
        (
            ["train", "game.cogsguard", "trainer.total_timesteps=12345"],
            "cogsguard.train",
            ["cogsguard.train", "trainer.total_timesteps=12345"],
        ),
        (
            ["train", "cogs_vs_clips", "env_name=cogsguard_8agents", "trainer.total_timesteps=12345"],
            "cogs_vs_clips.train",
            ["cogs_vs_clips.train", "env_name=cogsguard_8agents", "trainer.total_timesteps=12345"],
        ),
        (
            ["play", "cogs_vs_clips", "env_name=cogsguard_8agents", "max_steps=123"],
            "cogs_vs_clips.play",
            ["cogs_vs_clips.play", "env_name=cogsguard_8agents", "max_steps=123"],
        ),
        (
            ["play", "game.cogsguard", "max_steps=123"],
            "cogsguard.play",
            ["cogsguard.play", "max_steps=123"],
        ),
        (
            ["play", "overcogged", "max_steps=123"],
            "overcogged.play",
            ["overcogged.play", "max_steps=123"],
        ),
        (
            ["play", "hungercog", "max_steps=123"],
            "hungercog.play",
            ["hungercog.play", "max_steps=123"],
        ),
        (
            ["train", "hungercog", "trainer.total_timesteps=12345"],
            "hungercog.train",
            ["hungercog.train", "trainer.total_timesteps=12345"],
        ),
        (
            ["play", "tribal_village", "max_steps=123"],
            "tribal_village.play",
            ["tribal_village.play", "max_steps=123"],
        ),
        (
            ["play", "amongcog", "max_steps=123"],
            "amongcog.play",
            ["amongcog.play", "max_steps=123"],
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
