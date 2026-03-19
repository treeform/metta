from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

from cog_cyborg.runtime.artifacts import (
    DEBUG_ARTIFACT_DIR_ENV,
    prepare_debug_artifact_root,
    render_debug_artifact_summary,
)

_DEFAULT_ACTION_TIMEOUT_MS = 30_000


def _render_was_explicit(args: list[str]) -> bool:
    return any(arg in {"-r", "--render"} or arg.startswith("--render=") for arg in args)


def _action_timeout_was_explicit(args: list[str]) -> bool:
    return any(arg == "--action-timeout-ms" or arg.startswith("--action-timeout-ms=") for arg in args)


def _normalize_play_args(raw_args: list[str]) -> list[str]:
    play_args = list(raw_args)
    if play_args and play_args[0] == "--":
        play_args = play_args[1:]
    if play_args[:2] == ["cogames", "play"]:
        return play_args[2:]
    if play_args[:1] == ["play"]:
        return play_args[1:]
    return play_args


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run `cogames play` with cyborg artifact capture and a transcript summary."
    )
    parser.add_argument("--artifact-dir", type=Path, help="Directory to store cyborg artifacts.")
    parser.add_argument("--tail-lines", type=int, default=20, help="Number of transcript lines to print.")
    parser.add_argument(
        "play_args",
        nargs=argparse.REMAINDER,
        help="Arguments forwarded to `cogames play`. Prefix them with `--` to separate wrapper flags.",
    )
    parsed = parser.parse_args(argv)
    play_args = _normalize_play_args(parsed.play_args)
    if not play_args:
        parser.error("pass `cogames play` arguments after `--`")

    artifact_root = prepare_debug_artifact_root(parsed.artifact_dir)
    command = ["cogames", "play", *play_args]
    if not _action_timeout_was_explicit(play_args):
        command.extend(["--action-timeout-ms", str(_DEFAULT_ACTION_TIMEOUT_MS)])
    if not _render_was_explicit(play_args):
        command.extend(["--render", "log"])

    env = os.environ.copy()
    env[DEBUG_ARTIFACT_DIR_ENV] = str(artifact_root)

    print(f"Policy debug artifacts: {artifact_root}")
    completed = subprocess.run(command, env=env, check=False)
    print()
    print(render_debug_artifact_summary(artifact_root, tail_lines=parsed.tail_lines))
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
