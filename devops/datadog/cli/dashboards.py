"""CLI commands for Datadog dashboard management."""

from __future__ import annotations

import json

import typer

dashboards_app = typer.Typer(
    help="Manage Datadog dashboards as code",
    no_args_is_help=True,
)


@dashboards_app.command("sync")
def dashboards_sync(
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print dashboard configs without syncing to Datadog.",
    ),
    title_filter: str | None = typer.Option(
        None,
        "--title",
        "-t",
        help="Only sync dashboards whose title contains this substring.",
    ),
) -> None:
    """Sync dashboard definitions to Datadog."""
    from devops.datadog.dashboards import get_all_dashboard_configs  # noqa: PLC0415
    from devops.datadog.dashboards_client import DatadogDashboardsClient  # noqa: PLC0415

    configs = get_all_dashboard_configs()
    if title_filter:
        configs = [c for c in configs if title_filter.lower() in c["title"].lower()]

    if dry_run:
        typer.echo(f"Would sync {len(configs)} dashboards:\n")
        typer.echo(json.dumps(configs, indent=2))
        return

    client = DatadogDashboardsClient()
    for config in configs:
        result = client.sync_dashboard(config)
        typer.echo(f"Synced: {result['title']} (id={result['id']})")

    typer.echo(f"\nSynced {len(configs)} dashboards to Datadog")


@dashboards_app.command("list")
def dashboards_list(
    title_filter: str | None = typer.Option(
        None,
        "--title",
        "-t",
        help="Filter dashboards by title (substring match).",
    ),
    managed_only: bool = typer.Option(
        False,
        "--managed",
        help="Only show dashboards managed by code (tagged 'managed-by:code').",
    ),
) -> None:
    """List dashboards from Datadog."""
    from devops.datadog.dashboards import get_all_dashboard_configs  # noqa: PLC0415
    from devops.datadog.dashboards_client import DatadogDashboardsClient  # noqa: PLC0415

    client = DatadogDashboardsClient()
    dashboards = client.list_dashboards()

    if title_filter:
        dashboards = [d for d in dashboards if title_filter.lower() in d.get("title", "").lower()]

    if managed_only:
        managed_titles = {config["title"] for config in get_all_dashboard_configs()}
        dashboards = [d for d in dashboards if d.get("title") in managed_titles]

    typer.echo(f"Found {len(dashboards)} dashboards:\n")
    for d in dashboards:
        typer.echo(f"  [{d['id']}] {d['title']}")
