import os

import typer

from softmax.wt.app import app
from softmax.wt.devcontainer import DEFAULT_CONFIG, exec_shell
from softmax.wt.profile import Mode, check_nono, read_profile
from softmax.wt.worktree import complete_worktree_name, git_root


@app.command()
def attach(
    name: str = typer.Argument(help="Name of the worktree to attach to", autocompletion=complete_worktree_name),
    config: str = typer.Option(
        DEFAULT_CONFIG,
        "--config",
        "-c",
        help="Path to devcontainer.json (relative to repo root, devcontainer mode only)",
    ),
):
    """Attach to a worktree session."""
    worktree_path = git_root() / ".worktrees" / name

    if not worktree_path.exists():
        typer.echo(f"Worktree not found: {worktree_path}")
        raise typer.Exit(1)

    mode = read_profile(worktree_path)

    if mode == Mode.nono:
        err = check_nono()
        if err:
            typer.echo(err)
            raise typer.Exit(1)

    if mode == Mode.raw:
        typer.echo(f"Opening shell in {worktree_path}")
        os.chdir(worktree_path)
        os.execvp(os.environ.get("SHELL", "bash"), [os.environ.get("SHELL", "bash")])
    elif mode == Mode.nono:
        typer.echo("Starting nono session...")
        os.chdir(worktree_path)
        os.execvp(
            "nono",
            ["nono", "run", "-p", "metta-cc", "--allow-cwd", "--", "claude"],
        )
    elif mode == Mode.devcontainer:
        exec_shell(worktree_path, config)
