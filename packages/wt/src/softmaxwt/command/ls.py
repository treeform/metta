import typer
from rich.console import Console
from rich.table import Table

from softmaxwt.app import app
from softmaxwt.isolation.common import IsolatedSession
from softmaxwt.isolation.registry import all_isolation_backends
from softmaxwt.worktree import list_worktrees


@app.command()
def ls():
    """List current worktrees and their status."""
    worktrees = list_worktrees()

    if not worktrees:
        typer.echo("No worktrees found.")
        return

    sessions_by_path: dict[str, list[IsolatedSession]] = {}
    for backend in all_isolation_backends():
        for wt in worktrees:
            if wt.path.exists():
                for s in backend.list_sessions(wt.path):
                    if s.status == "running":
                        sessions_by_path.setdefault(str(wt.path), []).append(s)

    table = Table(box=None, pad_edge=False)
    table.add_column("Name", style="bold")
    table.add_column("Branch", style="cyan")
    table.add_column("HEAD", style="dim")
    table.add_column("Sessions")

    for wt in worktrees:
        if not wt.path.exists():
            table.add_row(
                wt.path.name,
                wt.branch,
                wt.head[:8],
                "[red]REMOVED[/]",
            )
            continue

        sessions = sessions_by_path.get(str(wt.path), [])
        if sessions:
            session_str = ", ".join(s.description() for s in sessions)
        else:
            session_str = "[dim]-[/]"

        table.add_row(wt.path.name, wt.branch, wt.head[:8], session_str)

    Console().print(table)
