import typer

from softmaxwt.app import app
from softmaxwt.command.destroy import destroy_worktree
from softmaxwt.worktree import list_worktrees


@app.command()
def gc():
    """Remove all worktrees whose directories no longer exist (marked REMOVED in `wt ls`)."""
    removed = [wt for wt in list_worktrees() if not wt.path.exists()]

    if not removed:
        typer.echo("No removed worktrees to clean up.")
        return

    typer.echo(typer.style("The following worktrees will be destroyed:", fg=typer.colors.YELLOW))
    for wt in removed:
        name = typer.style(wt.path.name, bold=True)
        branch = typer.style(wt.branch, fg=typer.colors.CYAN)
        typer.echo(f"  {name}  (branch: {branch})")

    if not typer.confirm(typer.style("Proceed?", fg=typer.colors.RED, bold=True)):
        raise typer.Abort()

    for wt in removed:
        destroy_worktree(wt)

    typer.echo("Done.")
