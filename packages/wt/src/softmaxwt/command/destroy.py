import subprocess

import typer

from softmaxwt.app import app
from softmaxwt.isolation.registry import get_isolation_backend
from softmaxwt.profile import read_profile
from softmaxwt.worktree import Worktree, complete_worktree_name, git_root


def destroy_worktree(wt: Worktree) -> None:
    """Stop the container (if any), remove the worktree, and delete its branch."""
    name = wt.path.name
    branch = f"wt/{name}"

    if wt.path.exists():
        mode = read_profile(wt.path)
        isolation_backend = get_isolation_backend(mode)
        isolation_backend.destroy(git_root(), wt.path, name)

        typer.echo(f"Removing worktree {name}...")
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(wt.path)],
            check=True,
        )
    else:
        typer.echo(f"Worktree {name} already removed, pruning...")
        subprocess.run(["git", "worktree", "prune"], check=True)

    # Best-effort: branch may already be gone after prune/remove.
    result = subprocess.run(["git", "branch", "-D", branch], capture_output=True)
    if result.returncode == 0:
        typer.echo(f"Deleted branch {branch}")


@app.command()
def destroy(name: str = typer.Argument(help="Name of the worktree to destroy", autocompletion=complete_worktree_name)):
    """Stop the container (if any) and remove the worktree."""
    worktree_path = git_root() / ".worktrees" / name
    wt = Worktree(path=worktree_path, branch="", head="")
    destroy_worktree(wt)
    typer.echo("Done.")
