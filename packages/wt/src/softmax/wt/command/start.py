import typer

from softmax.wt.app import app
from softmax.wt.worktree import complete_worktree_name


@app.command()
def start(name: str = typer.Argument(help="Name of the worktree to start", autocompletion=complete_worktree_name)):
    """Start a session for an existing worktree."""
    typer.echo("not implemented, TODO")
    raise typer.Exit(1)
