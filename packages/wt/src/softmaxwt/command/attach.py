import typer

from softmaxwt.app import app
from softmaxwt.isolation.registry import get_isolation_backend
from softmaxwt.profile import read_profile
from softmaxwt.shells import ShellType
from softmaxwt.worktree import complete_worktree_name, git_root


@app.command()
def attach(
    name: str = typer.Argument(help="Name of the worktree to attach to", autocompletion=complete_worktree_name),
    shell: ShellType = typer.Option(
        ShellType.shell,
        "--shell",
        "-s",
        help="Shell mode",
    ),
):
    """Attach to a worktree session."""
    root = git_root()
    worktree_path = root / ".worktrees" / name

    if not worktree_path.exists():
        typer.echo(f"Worktree not found: {worktree_path}")
        raise typer.Exit(1)

    isolation_mode = read_profile(worktree_path)

    isolation_backend = get_isolation_backend(isolation_mode)
    isolation_backend.attach(root, worktree_path, name, shell)
