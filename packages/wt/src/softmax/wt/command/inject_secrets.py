import typer

from softmax.wt.app import app
from softmax.wt.worktree import complete_worktree_name


@app.command()
def inject_secrets(
    bundle: str = typer.Argument(help="Secret bundle name from config"),
    name: str = typer.Argument(help="Name of the worktree to inject into", autocompletion=complete_worktree_name),
):
    """Copy secrets into a running devcontainer."""
    typer.echo("not implemented, TODO")
    raise typer.Exit(1)
