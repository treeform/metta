import typer

from softmax.wt.app import app
from softmax.wt.worktree import complete_worktree_name


@app.command()
def stop(name: str = typer.Argument(help="Name of the worktree to stop", autocompletion=complete_worktree_name)):
    """Stop a session without destroying the worktree."""
    typer.echo("not implemented, TODO")
    raise typer.Exit(1)
