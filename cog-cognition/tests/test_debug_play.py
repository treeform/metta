from __future__ import annotations

import subprocess
from pathlib import Path

import cog_cognition.debug_play as debug_play
from cog_cyborg.runtime.artifacts import DEBUG_ARTIFACT_DIR_ENV


def test_debug_play_defaults_to_log_and_prints_summary(monkeypatch, tmp_path: Path, capsys) -> None:
    captured: dict[str, object] = {}

    def _fake_run(command: list[str], *, env: dict[str, str], check: bool) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured["env"] = env
        captured["check"] = check
        artifact_root = Path(env[DEBUG_ARTIFACT_DIR_ENV])
        transcript_path = artifact_root / "agent-0" / "review_transcript.log"
        transcript_path.parent.mkdir(parents=True, exist_ok=True)
        transcript_path.write_text(
            "error: TypeError: 'SemanticEntity' object is not subscriptable\n",
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(debug_play.subprocess, "run", _fake_run)

    exit_code = debug_play.main(
        [
            "--artifact-dir",
            str(tmp_path),
            "--",
            "-m",
            "machina_1",
            "-p",
            "class=noop",
        ]
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert captured["check"] is False
    assert captured["command"] == [
        "cogames",
        "play",
        "-m",
        "machina_1",
        "-p",
        "class=noop",
        "--action-timeout-ms",
        "30000",
        "--render",
        "log",
    ]
    assert Path(str(captured["env"][DEBUG_ARTIFACT_DIR_ENV])) == tmp_path.resolve()
    assert "Policy Debug Artifacts" in output
    assert "SemanticEntity" in output


def test_debug_play_preserves_explicit_render(monkeypatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}

    def _fake_run(command: list[str], *, env: dict[str, str], check: bool) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured["env"] = env
        captured["check"] = check
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(debug_play.subprocess, "run", _fake_run)

    exit_code = debug_play.main(
        [
            "--artifact-dir",
            str(tmp_path),
            "--",
            "-m",
            "machina_1",
            "--render",
            "unicode",
            "-p",
            "class=noop",
        ]
    )

    assert exit_code == 0
    assert captured["command"] == [
        "cogames",
        "play",
        "-m",
        "machina_1",
        "--render",
        "unicode",
        "-p",
        "class=noop",
        "--action-timeout-ms",
        "30000",
    ]


def test_debug_play_preserves_explicit_action_timeout(monkeypatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}

    def _fake_run(command: list[str], *, env: dict[str, str], check: bool) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured["env"] = env
        captured["check"] = check
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(debug_play.subprocess, "run", _fake_run)

    exit_code = debug_play.main(
        [
            "--artifact-dir",
            str(tmp_path),
            "--",
            "-m",
            "machina_1",
            "-p",
            "class=noop",
            "--action-timeout-ms",
            "1234",
        ]
    )

    assert exit_code == 0
    assert captured["command"] == [
        "cogames",
        "play",
        "-m",
        "machina_1",
        "-p",
        "class=noop",
        "--action-timeout-ms",
        "1234",
        "--render",
        "log",
    ]
