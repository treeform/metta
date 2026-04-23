import typer
from app import db
from app.invites import InviteStore
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="Maze Navigator admin CLI")
console = Console()


@app.callback()
def main():
    """Initialize database on CLI startup."""
    db.init()


@app.command()
def create_invite(
    name: str = typer.Option(..., help="Candidate name"),
    email: str = typer.Option(..., help="Candidate email"),
    host: str = typer.Option("http://localhost:8000", help="Server host URL"),
):
    """Create a new invite for a candidate."""
    store = InviteStore()
    invite = store.create(name=name, email=email)
    console.print(f"\nInvite created for [bold]{name}[/bold] ({email})")
    console.print(f"URL: [green]{host}/start/{invite.token}[/green]\n")


@app.command()
def list_invites():
    """List all invites and their status."""
    store = InviteStore()
    invites = store.list_all()
    if not invites:
        console.print("No invites found.")
        return
    table = Table(title="Invites")
    table.add_column("Name")
    table.add_column("Email")
    table.add_column("Created")
    table.add_column("Started")
    table.add_column("Completed")
    table.add_column("Revoked")
    for inv in invites:
        started = inv.started_at[:16] if inv.started_at else "-"
        completed = inv.completed_at[:16] if inv.completed_at else "-"
        table.add_row(
            inv.name,
            inv.email,
            inv.created_at[:16],
            started,
            completed,
            "YES" if inv.revoked else "-",
        )
    console.print(table)


@app.command()
def revoke_invite(token: str = typer.Option(..., help="Invite token to revoke")):
    """Revoke an invite so it can no longer be used."""
    store = InviteStore()
    if store.revoke(token):
        console.print(f"Invite [bold]{token}[/bold] revoked.")
    else:
        console.print(f"[red]Token not found:[/red] {token}")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
