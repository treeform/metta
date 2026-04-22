"""CLI commands for Datadog monitor management."""

from __future__ import annotations

import json
import os
from pathlib import Path

import typer

from devops.datadog.cli.shared import PRUNE_OPTION, PruneMode, dry_run_prune_summary, should_delete_candidates
from devops.datadog.github_client import GitHubClient
from devops.datadog.monitors import get_all_monitor_configs
from devops.datadog.monitors.client import DatadogMonitorsClient
from devops.datadog.monitors.diff import configs_by_key, diff_monitor_configs
from devops.datadog.monitors.preview import (
    format_preview_comment,
    load_production_monitors,
    make_preview_config,
    preview_scope_tags,
)

monitors_app = typer.Typer(
    help="Manage Datadog monitors as code",
    no_args_is_help=True,
)

preview_app = typer.Typer(
    help="Preview monitor management",
    no_args_is_help=True,
)
monitors_app.add_typer(preview_app, name="preview")


def managed_monitors_missing_from_code(monitors: list[dict], expected_names: set[str]) -> list[dict]:
    candidates = [
        monitor
        for monitor in monitors
        if "managed-by:code" in monitor.get("tags", [])
        and monitor.get("name") not in expected_names
        and monitor.get("type") != "synthetics alert"
    ]
    return sorted(candidates, key=lambda monitor: str(monitor.get("name", "")))


@monitors_app.command("sync")
def monitors_sync(
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print monitor configs without syncing to Datadog.",
    ),
    prune: PruneMode = PRUNE_OPTION,
    preview: bool = typer.Option(
        False,
        "--preview",
        help="Create muted preview monitors instead of syncing production.",
    ),
    pr: int | None = typer.Option(
        None,
        "--pr",
        help="PR number for preview mode.",
    ),
) -> None:
    """Sync monitor definitions to Datadog.

    Creates new monitors or updates existing ones to match the definitions in code.
    Monitors are matched by name.

    With --preview --pr N, creates muted preview copies of only new/changed
    monitors, scoped to the given PR.
    """
    client = DatadogMonitorsClient()

    if preview:
        if not pr or pr <= 0:
            typer.echo("Error: --preview requires --pr <positive-integer>")
            raise typer.Exit(1)
        _preview_sync(client, pr_number=pr, dry_run=dry_run)
        return

    _production_sync(client, dry_run=dry_run, prune=prune)


def _production_sync(
    client: DatadogMonitorsClient,
    *,
    dry_run: bool,
    prune: PruneMode,
) -> None:
    configs = get_all_monitor_configs()

    expected_names = {config["name"] for config in configs}

    live_monitors = client.list_monitors(monitor_tags="env:production,managed-by:code")
    deletion_candidates = managed_monitors_missing_from_code(live_monitors, expected_names)

    if dry_run:
        typer.echo(f"Would sync {len(configs)} monitors:\n")
        typer.echo(json.dumps(configs, indent=2))
        typer.echo("")
        typer.echo(f"Managed monitors not present in code: {len(deletion_candidates)}")
        typer.echo(dry_run_prune_summary(prune, len(deletion_candidates)))
        for monitor in deletion_candidates:
            typer.echo(f"  [{monitor['id']}] {monitor['name']}")
        return

    for config in configs:
        result = client.sync_monitor(config)
        typer.echo(f"Synced: {result['name']} (id={result['id']})")

    typer.echo(f"\nSynced {len(configs)} monitors to Datadog")

    live_monitors = client.list_monitors(monitor_tags="env:production,managed-by:code")
    deletion_candidates = managed_monitors_missing_from_code(live_monitors, expected_names)
    typer.echo(f"Managed monitors not present in code: {len(deletion_candidates)}")
    if not deletion_candidates:
        return

    for monitor in deletion_candidates:
        typer.echo(f"  [{monitor['id']}] {monitor['name']}")

    delete = should_delete_candidates(prune)
    if delete is None:
        delete = typer.confirm("Delete these monitors from Datadog?", default=False)

    if not delete:
        typer.echo(f"Skipped deletion (prune={prune.value}).")
        return

    for monitor in deletion_candidates:
        client.delete_monitor(monitor["id"])
        typer.echo(f"Deleted: {monitor['name']} (id={monitor['id']})")


def _preview_sync(
    client: DatadogMonitorsClient,
    *,
    pr_number: int,
    dry_run: bool,
) -> None:
    branch_configs = get_all_monitor_configs()
    main_configs = load_production_monitors(client)

    diff = diff_monitor_configs(branch_configs, main_configs)

    preview_configs = [make_preview_config(config, pr_number=pr_number) for config in diff.added + diff.changed]

    typer.echo(
        f"Preview diff: {len(diff.added)} added, {len(diff.changed)} changed, "
        f"{len(diff.deleted)} deleted, {len(diff.unchanged)} unchanged"
    )

    if dry_run:
        typer.echo(f"\nWould sync {len(preview_configs)} preview monitors:\n")
        typer.echo(json.dumps(preview_configs, indent=2))
        return

    synced_monitors = []
    for config in preview_configs:
        result = client.sync_monitor(config)
        synced_monitors.append(result)
        typer.echo(f"Synced preview: {result['name']} (id={result['id']})")

    scope_tags = preview_scope_tags(pr_number)
    live_previews = client.list_monitors(monitor_tags=scope_tags)
    expected_names = {c["name"] for c in preview_configs}
    stale = [m for m in live_previews if m["name"] not in expected_names]
    for monitor in stale:
        client.delete_monitor(monitor["id"])
        typer.echo(f"Pruned stale preview: {monitor['name']} (id={monitor['id']})")

    typer.echo(f"\nSynced {len(synced_monitors)} preview monitors for PR #{pr_number}")

    prod_by_name: dict[str, dict] = {}
    if diff.deleted:
        live_prod = client.list_monitors(monitor_tags="env:production,managed-by:code")
        prod_by_name = {m["name"]: m for m in live_prod}

    main_by_key = configs_by_key(main_configs)
    comment = format_preview_comment(diff, synced_monitors, main_by_key, prod_by_name)
    summary_path = Path("/tmp/monitor-preview-summary.json")
    summary_path.write_text(json.dumps({"comment": comment}))
    typer.echo(f"Wrote preview summary to {summary_path}")


@preview_app.command("cleanup")
def preview_cleanup(
    pr: int = typer.Option(
        ...,
        "--pr",
        help="PR number to clean up previews for.",
    ),
) -> None:
    """Delete all preview monitors for a specific PR."""
    client = DatadogMonitorsClient()
    monitors = client.list_monitors(monitor_tags=preview_scope_tags(pr))
    if not monitors:
        typer.echo(f"No preview monitors found for PR #{pr}.")
        return
    for monitor in monitors:
        client.delete_monitor(monitor["id"])
        typer.echo(f"Deleted: {monitor['name']} (id={monitor['id']})")
    typer.echo(f"Cleaned up {len(monitors)} preview monitors for PR #{pr}")


@preview_app.command("cleanup-orphaned")
def preview_cleanup_orphaned() -> None:
    """Delete preview monitors whose PRs are no longer open."""

    client = DatadogMonitorsClient()
    monitors = client.list_monitors(monitor_tags="env:preview,managed-by:code")

    if not monitors:
        typer.echo("No preview monitors found.")
        return

    gh = GitHubClient(token=os.environ.get("GITHUB_TOKEN"))
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not repo:
        typer.echo("Error: GITHUB_REPOSITORY environment variable not set")
        raise typer.Exit(1)

    monitors_by_pr: dict[int, list[dict]] = {}
    for monitor in monitors:
        pr_tag = next((t for t in monitor.get("tags", []) if t.startswith("pr:")), None)
        if not pr_tag:
            continue
        pr_num = int(pr_tag.split(":")[1])
        monitors_by_pr.setdefault(pr_num, []).append(monitor)

    deleted = 0
    for pr_num, pr_monitors in monitors_by_pr.items():
        pr_data = gh.get_pull_request(repo, pr_num)
        if pr_data.get("state") == "open":
            continue
        state = pr_data.get("state")
        for monitor in pr_monitors:
            client.delete_monitor(monitor["id"])
            typer.echo(f"Deleted orphaned: {monitor['name']} (PR #{pr_num}, state={state})")
            deleted += 1

    typer.echo(f"Cleaned up {deleted} orphaned preview monitors")


@monitors_app.command("list")
def monitors_list(
    name_filter: str | None = typer.Option(
        None,
        "--name",
        "-n",
        help="Filter monitors by name (substring match).",
    ),
    managed_only: bool = typer.Option(
        False,
        "--managed",
        help="Only show monitors managed by code (tagged 'managed-by:code').",
    ),
) -> None:
    """List monitors from Datadog."""
    client = DatadogMonitorsClient()
    monitors = client.list_monitors(
        name_filter=name_filter,
        monitor_tags="managed-by:code" if managed_only else None,
    )

    typer.echo(f"Found {len(monitors)} monitors:\n")
    for m in monitors:
        typer.echo(f"  [{m['id']}] {m['name']}")
