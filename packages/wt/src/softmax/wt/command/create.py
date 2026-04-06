import os
import shutil
import subprocess
from pathlib import Path

import rich
import typer

from softmax.wt.app import app
from softmax.wt.devcontainer import DEFAULT_CONFIG, exec_shell
from softmax.wt.profile import Mode, check_nono, write_profile
from softmax.wt.worktree import git_root

# Gitignored files to copy from the main repo into new worktrees.
# Globs are relative to the repo root.
COPY_SECRETS = [
    ".devcontainer/.env",
    ".devcontainer/**/.env",
]


def _copy_secrets(root: Path, worktree_path: Path) -> None:
    """Copy gitignored secret files from the main repo into the worktree."""
    for pattern in COPY_SECRETS:
        for src in root.glob(pattern):
            rel = src.relative_to(root)
            dst = worktree_path / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            typer.echo(f"Copied secret: {rel}")


@app.command()
def create(
    name: str = typer.Argument(help="Name for the worktree"),
    mode: Mode = typer.Option(
        Mode.nono,
        "--mode",
        "-m",
        help="Isolation mode",
    ),
    config: str = typer.Option(
        DEFAULT_CONFIG,
        "--config",
        "-c",
        help="Path to devcontainer.json (relative to repo root, devcontainer mode only)",
    ),
):
    """Create a new git worktree and launch it in the chosen mode."""
    root = git_root()
    worktree_path = root / ".worktrees" / name
    branch = f"wt/{name}"

    if worktree_path.exists():
        typer.echo(f"Worktree already exists: {worktree_path}")
        raise typer.Exit(1)

    if mode == Mode.nono:
        err = check_nono()
        if err:
            typer.echo(err)
            raise typer.Exit(1)

    # Create worktree with relative paths (required for devcontainer git mount).
    typer.echo(f"Creating worktree at {worktree_path} (branch: {branch})")
    subprocess.run(
        [
            "git",
            "worktree",
            "add",
            "--relative-paths",
            "-b",
            branch,
            str(worktree_path),
        ],
        check=True,
    )

    # Copy gitignored secrets.
    _copy_secrets(root, worktree_path)

    # Write mode profile.
    write_profile(worktree_path, mode)

    if mode == Mode.raw:
        rich.print(f"Ready at [bold]{worktree_path}[/bold]")
    elif mode == Mode.nono:
        typer.echo("Starting nono session...")
        os.chdir(worktree_path)
        os.execvp(
            "nono",
            ["nono", "run", "-p", "metta-cc", "--allow-cwd", "--", "claude"],
        )
    elif mode == Mode.devcontainer:
        config_path = str(worktree_path / config)
        typer.echo(f"Starting devcontainer (config: {config})")
        result = subprocess.run(
            [
                "devcontainer",
                "up",
                "--workspace-folder",
                str(worktree_path),
                "--config",
                config_path,
                "--mount-git-worktree-common-dir",
            ],
        )
        if result.returncode != 0:
            typer.echo("devcontainer up failed")
            raise typer.Exit(1)

        typer.echo("Connecting...")
        exec_shell(worktree_path, config)
