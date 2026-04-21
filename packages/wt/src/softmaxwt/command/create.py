import subprocess

import rich
import typer

from softmaxwt.app import app
from softmaxwt.isolation.registry import get_isolation_backend
from softmaxwt.profile import IsolationMode, write_profile
from softmaxwt.shells import ShellType
from softmaxwt.worktree import git_root


@app.command()
def create(
    name: str = typer.Argument(help="Name for the worktree"),
    isolation_mode: IsolationMode = typer.Option(
        IsolationMode.nono,
        "--mode",
        "-m",
        help="Isolation mode",
    ),
    shell: ShellType = typer.Option(
        ShellType.claude,
        "--shell",
        "-s",
        help="Shell mode",
    ),
):
    """Create a new git worktree and launch it in the chosen mode."""
    root = git_root()
    worktree_path = root / ".worktrees" / name
    branch = f"wt/{name}"

    if worktree_path.exists():
        typer.echo(f"Worktree already exists: {worktree_path}")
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

    # Write mode profile.
    write_profile(worktree_path, isolation_mode)
    rich.print(f"Worktree created at [bold]{worktree_path}[/bold]")

    isolation_backend = get_isolation_backend(isolation_mode)
    isolation_backend.create(root, worktree_path, name)

    typer.echo("Attaching...")
    isolation_backend.attach(root, worktree_path, name, shell)
