from pathlib import Path
from typing import Optional

import typer

from softmaxwt.app import app
from softmaxwt.isolation.common import IsolationMode
from softmaxwt.isolation.registry import get_isolation_backend
from softmaxwt.shells import ShellType
from softmaxwt.worktree import complete_worktree_name, git_root


def _infer_worktree_name() -> str | None:
    """If cwd is inside .worktrees/<name>, return <name>."""
    cwd = Path.cwd()
    for parent in [cwd, *cwd.parents]:
        if parent.parent.name == ".worktrees":
            return parent.name
    return None


@app.command()
def attach(
    name: Optional[str] = typer.Argument(
        None,
        help="Name of the worktree to attach to (inferred from cwd if omitted)",
        autocompletion=complete_worktree_name,
    ),
    isolation_mode: IsolationMode = typer.Option(
        IsolationMode.nono,
        "--mode",
        "-m",
        help="Isolation mode",
    ),
    shell: ShellType = typer.Option(
        ShellType.shell,
        "--shell",
        "-s",
        help="Shell mode",
    ),
):
    """Attach to a worktree session."""
    if name is None:
        name = _infer_worktree_name()
        if name is None:
            typer.echo("Not inside a worktree — please specify a name.")
            raise typer.Exit(1)

    root = git_root()
    worktree_path = root / ".worktrees" / name

    if not worktree_path.exists():
        typer.echo(f"Worktree not found: {worktree_path}")
        raise typer.Exit(1)

    isolation_backend = get_isolation_backend(isolation_mode)
    isolation_backend.attach(root, worktree_path, name, shell)
