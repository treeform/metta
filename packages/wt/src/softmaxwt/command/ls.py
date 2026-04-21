import typer
from rich.console import Console
from rich.table import Table

from softmaxwt.app import app
from softmaxwt.isolation.devcontainer import list_devcontainers
from softmaxwt.profile import read_profile
from softmaxwt.worktree import list_worktrees


@app.command()
def ls():
    """List current worktrees and their status."""
    worktrees = list_worktrees()
    containers = list_devcontainers()

    if not worktrees:
        typer.echo("No worktrees found.")
        return

    table = Table(box=None, pad_edge=False)
    table.add_column("Name", style="bold")
    table.add_column("Branch", style="cyan")
    table.add_column("HEAD", style="dim")
    table.add_column("Mode")
    table.add_column("Container")

    for wt in worktrees:
        if not wt.path.exists():
            table.add_row(
                wt.path.name,
                wt.branch,
                wt.head[:8],
                "[red]REMOVED[/]",
                "[dim]-[/]",
            )
            continue

        # Mode.
        mode_str = "[dim]-[/]"
        profile_path = wt.path / ".wtprofile.json"
        if profile_path.exists():
            mode_str = read_profile(wt.path).value

        # Container status (only relevant for devcontainer mode).
        container = containers.get(str(wt.path))
        if container:
            color = "green" if container.status == "running" else "yellow"
            dc_status = f"[{color}]{container.status}[/]"
        else:
            dc_status = "[dim]-[/]"

        table.add_row(wt.path.name, wt.branch, wt.head[:8], mode_str, dc_status)

    Console().print(table)
