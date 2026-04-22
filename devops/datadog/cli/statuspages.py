"""CLI commands for Datadog status page discovery."""

from __future__ import annotations

import typer

statuspages_app = typer.Typer(
    help="Discover Datadog Status Page and component IDs",
    no_args_is_help=True,
)


@statuspages_app.command("list")
def statuspages_list(
    page_id: str | None = typer.Option(
        None,
        "--page-id",
        help="Show components for a specific status page.",
    ),
) -> None:
    """List status pages and their components from Datadog.

    Without --page-id, lists all status pages with their IDs.
    With --page-id, lists all components and groups for that page.
    """
    from devops.datadog.statuspages_client import DatadogStatusPagesClient  # noqa: PLC0415

    client = DatadogStatusPagesClient()

    if page_id:
        page = client.get_page(page_id)
        attrs = page.get("attributes", {})
        typer.echo(f"Status Page: {attrs.get('name', '?')}")
        typer.echo(f"  ID: {page.get('id', '?')}\n")

        components = attrs.get("components", [])
        for component in components:
            ctype = component.get("type", "component")
            typer.echo(f"  [{ctype}] {component.get('name', '?')}")
            typer.echo(f"    ID: {component.get('id', '?')}")
            if ctype == "group":
                for child in component.get("components", []):
                    typer.echo(f"    [component] {child.get('name', '?')}")
                    typer.echo(f"      ID: {child.get('id', '?')}")
        return

    pages = client.list_pages()
    typer.echo(f"Found {len(pages)} status pages:\n")
    for p in pages:
        attrs = p.get("attributes", {})
        typer.echo(f"  [{p.get('id', '?')}] {attrs.get('name', '?')}")
