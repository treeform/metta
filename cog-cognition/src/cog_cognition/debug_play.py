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


def _option_was_explicit(args: list[str], option: str, *, short_option: str | None = None) -> bool:
    """Return whether forwarded CLI args already set a given option."""
    option_names = {option}
    if short_option is not None:
        option_names.add(short_option)
    return any(arg in option_names or arg.startswith(f"{option}=") for arg in args)


def _normalize_play_args(raw_args: list[str]) -> list[str]:
    """Strip wrapper separators and redundant `cogames play` prefixes from forwarded args."""
    play_args = list(raw_args)
    if play_args and play_args[0] == "--":
        play_args = play_args[1:]
    if play_args[:2] == ["cogames", "play"]:
        play_args = play_args[2:]
    elif play_args[:1] == ["play"]:
        play_args = play_args[1:]
    return play_args


def _build_play_command(play_args: list[str]) -> list[str]:
    """Apply default debug-play flags unless the forwarded command already set them."""
    command = ["cogames", "play", *play_args]
    if not _option_was_explicit(play_args, "--action-timeout-ms"):
        command.extend(["--action-timeout-ms", str(_DEFAULT_ACTION_TIMEOUT_MS)])
    if not _option_was_explicit(play_args, "--render", short_option="-r"):
        command.extend(["--render", "log"])
    return command


def main(argv: list[str] | None = None) -> int:
    """Run `cogames play` with debug artifact capture and a summary of the results."""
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
    command = _build_play_command(play_args)

    artifact_root = prepare_debug_artifact_root(parsed.artifact_dir)
    env = os.environ.copy()
    env[DEBUG_ARTIFACT_DIR_ENV] = str(artifact_root)

    print(f"Policy debug artifacts: {artifact_root}")
    completed = subprocess.run(command, env=env, check=False)
    print()
    print(render_debug_artifact_summary(artifact_root, tail_lines=parsed.tail_lines))
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
