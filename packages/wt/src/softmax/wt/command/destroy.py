import subprocess

import typer

from softmax.wt.app import app
from softmax.wt.docker import list_devcontainers
from softmax.wt.profile import Mode, read_profile
from softmax.wt.worktree import complete_worktree_name, git_root


@app.command()
def destroy(name: str = typer.Argument(help="Name of the worktree to destroy", autocompletion=complete_worktree_name)):
    """Stop the container (if any) and remove the worktree."""
    worktree_path = git_root() / ".worktrees" / name

    branch = f"wt/{name}"

    if worktree_path.exists():
        mode = read_profile(worktree_path)
        if mode == Mode.devcontainer:
            container = list_devcontainers().get(str(worktree_path))
            if container:
                typer.echo(f"Removing container {container.container_id[:12]}...")
                subprocess.run(
                    ["docker", "rm", "-f", container.container_id],
                    check=True,
                )

        typer.echo(f"Removing worktree {name}...")
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree_path)],
            check=True,
        )
    else:
        typer.echo("Worktree directory already removed, pruning...")
        subprocess.run(["git", "worktree", "prune"], check=True)

    # Best-effort: branch may already be gone after prune/remove.
    result = subprocess.run(["git", "branch", "-D", branch], capture_output=True)
    if result.returncode == 0:
        typer.echo(f"Deleted branch {branch}")
    typer.echo("Done.")
