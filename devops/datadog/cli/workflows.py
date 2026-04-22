"""CLI commands for Datadog workflow automation management."""

from __future__ import annotations

import typer

workflows_app = typer.Typer(
    help="Manage Datadog workflow automations as code",
    no_args_is_help=True,
)


@workflows_app.command("sync")
def workflows_sync(
    dry_run: bool = typer.Option(False, "--dry-run", help="Print sync plan without making changes."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show full spec diff for each change."),
) -> None:
    """Sync workflow automation definitions to Datadog."""
    from devops.datadog.workflows.sync_notifications import sync as do_sync  # noqa: PLC0415

    do_sync(dry_run=dry_run, verbose=verbose)


@workflows_app.command("list")
def workflows_list() -> None:
    """List workflow automations from Datadog."""
    from devops.datadog.workflows_client import DatadogWorkflowsClient  # noqa: PLC0415

    client = DatadogWorkflowsClient()
    workflows = client.list_workflows_full()

    typer.echo(f"Found {len(workflows)} workflows:\n")
    for wf in workflows:
        attrs = wf.get("attributes", {})
        handle = (attrs.get("spec") or {}).get("handle", "?")
        typer.echo(f"  [{wf.get('id', '?')}] {attrs.get('name', '?')} (handle={handle})")
