"""CLI for Datadog CI metrics collector and monitor management."""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

import typer

from devops.datadog.collectors.ci_collector import CICollector
from devops.datadog.datadog_client import DatadogMetricsClient
from devops.datadog.models import MetricSample

if TYPE_CHECKING:
    from devops.datadog.monitors_client import DatadogMonitorsClient

app = typer.Typer(
    help="Datadog CLI for metrics collection and monitor management",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

monitors_app = typer.Typer(
    help="Manage Datadog monitors as code",
    no_args_is_help=True,
)
app.add_typer(monitors_app, name="monitors")

preview_app = typer.Typer(
    help="Preview monitor management",
    no_args_is_help=True,
)
monitors_app.add_typer(preview_app, name="preview")

synthetics_app = typer.Typer(
    help="Manage Datadog synthetic tests as code",
    no_args_is_help=True,
)
app.add_typer(synthetics_app, name="synthetics")

dashboards_app = typer.Typer(
    help="Manage Datadog dashboards as code",
    no_args_is_help=True,
)
app.add_typer(dashboards_app, name="dashboards")

statuspages_app = typer.Typer(
    help="Discover Datadog Status Page and component IDs",
    no_args_is_help=True,
)
app.add_typer(statuspages_app, name="statuspages")

workflows_app = typer.Typer(
    help="Manage Datadog workflow automations as code",
    no_args_is_help=True,
)
app.add_typer(workflows_app, name="workflows")


class PruneMode(str, Enum):
    YES = "yes"
    NO = "no"
    ASK = "ask"


PRUNE_OPTION = typer.Option(
    PruneMode.ASK,
    "--prune",
    help="Delete managed monitors that are no longer defined in code (yes|no|ask).",
)


def _managed_monitors_missing_from_code(monitors: list[dict], expected_names: set[str]) -> list[dict]:
    candidates = [
        monitor
        for monitor in monitors
        if "managed-by:code" in monitor.get("tags", [])
        and monitor.get("name") not in expected_names
        and monitor.get("type") != "synthetics alert"
    ]
    return sorted(candidates, key=lambda monitor: str(monitor.get("name", "")))


def _should_delete_candidates(prune: PruneMode) -> bool | None:
    if prune is PruneMode.YES:
        return True
    if prune is PruneMode.NO:
        return False
    return None


def _dry_run_prune_summary(prune: PruneMode, candidate_count: int) -> str:
    if candidate_count == 0:
        return f"Dry-run prune behavior: no candidates (prune={prune.value})."
    if prune is PruneMode.YES:
        return "Dry-run prune behavior: would delete these candidates (prune=yes)."
    if prune is PruneMode.NO:
        return "Dry-run prune behavior: would not delete these candidates (prune=no)."
    return "Dry-run prune behavior: would prompt before deleting these candidates (prune=ask)."


@app.command()
def collect(
    push: bool = typer.Option(
        False,
        "--push",
        help="Submit collected metrics to Datadog.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print metrics instead of pushing to Datadog.",
    ),
    output: Path | None = typer.Option(  # noqa: B008
        None,
        "--output",
        "-o",
        help="Optional path to write JSON payload (useful for debugging).",
    ),
) -> None:
    """Collect CI metrics and optionally push to Datadog."""
    if push and dry_run:
        typer.echo("Error: --push and --dry-run are mutually exclusive")
        raise typer.Exit(1)

    collector = CICollector()
    samples = collector.collect()
    _handle_samples(samples, dry_run=dry_run, output=output)
    if push:
        DatadogMetricsClient().submit(samples)
        typer.echo("Metrics submitted to Datadog")


def _handle_samples(samples: list[MetricSample], *, dry_run: bool, output: Path | None) -> None:
    payload = [sample.to_dict() for sample in samples]
    if dry_run or not samples:
        typer.echo(json.dumps(payload, indent=2))
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, indent=2))
        typer.echo(f"Wrote payload to {output}")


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
    from devops.datadog.monitors_client import DatadogMonitorsClient  # noqa: PLC0415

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
    from devops.datadog.monitors import get_all_monitor_configs  # noqa: PLC0415

    configs = get_all_monitor_configs()

    expected_names = {config["name"] for config in configs}

    live_monitors = client.list_monitors(monitor_tags="env:production,managed-by:code")
    deletion_candidates = _managed_monitors_missing_from_code(live_monitors, expected_names)

    if dry_run:
        typer.echo(f"Would sync {len(configs)} monitors:\n")
        typer.echo(json.dumps(configs, indent=2))
        typer.echo("")
        typer.echo(f"Managed monitors not present in code: {len(deletion_candidates)}")
        typer.echo(_dry_run_prune_summary(prune, len(deletion_candidates)))
        for monitor in deletion_candidates:
            typer.echo(f"  [{monitor['id']}] {monitor['name']}")
        return

    for config in configs:
        result = client.sync_monitor(config)
        typer.echo(f"Synced: {result['name']} (id={result['id']})")

    typer.echo(f"\nSynced {len(configs)} monitors to Datadog")

    # Re-read monitors after sync in case updates changed tags or names.
    live_monitors = client.list_monitors(monitor_tags="env:production,managed-by:code")
    deletion_candidates = _managed_monitors_missing_from_code(live_monitors, expected_names)
    typer.echo(f"Managed monitors not present in code: {len(deletion_candidates)}")
    if not deletion_candidates:
        return

    for monitor in deletion_candidates:
        typer.echo(f"  [{monitor['id']}] {monitor['name']}")

    delete = _should_delete_candidates(prune)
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
    from devops.datadog.monitor_diff import diff_monitor_configs  # noqa: PLC0415
    from devops.datadog.monitor_preview import (  # noqa: PLC0415
        format_preview_comment,
        load_production_monitors,
        make_preview_config,
        preview_scope_tags,
    )
    from devops.datadog.monitors import get_all_monitor_configs  # noqa: PLC0415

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

    # Sync preview monitors
    synced_monitors = []
    for config in preview_configs:
        result = client.sync_monitor(config)
        synced_monitors.append(result)
        typer.echo(f"Synced preview: {result['name']} (id={result['id']})")

    # Prune stale previews within this PR's scope
    scope_tags = preview_scope_tags(pr_number)
    live_previews = client.list_monitors(monitor_tags=scope_tags)
    expected_names = {c["name"] for c in preview_configs}
    stale = [m for m in live_previews if m["name"] not in expected_names]
    for monitor in stale:
        client.delete_monitor(monitor["id"])
        typer.echo(f"Pruned stale preview: {monitor['name']} (id={monitor['id']})")

    typer.echo(f"\nSynced {len(synced_monitors)} preview monitors for PR #{pr_number}")

    # Build production monitor name→dict map for deleted-monitor links
    prod_by_name: dict[str, dict] = {}
    if diff.deleted:
        live_prod = client.list_monitors(monitor_tags="env:production,managed-by:code")
        prod_by_name = {m["name"]: m for m in live_prod}

    # Write summary for the workflow PR comment step
    from devops.datadog.monitor_diff import configs_by_key  # noqa: PLC0415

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
    from devops.datadog.monitor_preview import preview_scope_tags  # noqa: PLC0415
    from devops.datadog.monitors_client import DatadogMonitorsClient  # noqa: PLC0415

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
    import os  # noqa: PLC0415

    from devops.datadog.github_client import GitHubClient  # noqa: PLC0415
    from devops.datadog.monitors_client import DatadogMonitorsClient  # noqa: PLC0415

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

    # Group monitors by PR number to avoid redundant GitHub API calls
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
    from devops.datadog.monitors_client import DatadogMonitorsClient  # noqa: PLC0415

    client = DatadogMonitorsClient()
    monitors = client.list_monitors(name_filter=name_filter)

    if managed_only:
        monitors = [m for m in monitors if "managed-by:code" in m.get("tags", [])]

    typer.echo(f"Found {len(monitors)} monitors:\n")
    for m in monitors:
        typer.echo(f"  [{m['id']}] {m['name']}")


@synthetics_app.command("sync")
def synthetics_sync(
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print synthetic configs without syncing to Datadog.",
    ),
    prune: PruneMode = PRUNE_OPTION,
) -> None:
    """Sync synthetic test definitions to Datadog.

    Creates new synthetic tests or updates existing ones to match code definitions.
    Tests are matched by name.
    """
    from devops.datadog.synthetics import get_all_synthetic_configs  # noqa: PLC0415
    from devops.datadog.synthetics_client import DatadogSyntheticsClient  # noqa: PLC0415

    client = DatadogSyntheticsClient()
    configs = get_all_synthetic_configs()
    expected_names = {config["name"] for config in configs}

    managed_tags = ["managed-by:code", "service:sentinel"]
    live_tests = client.list_synthetics(tags=managed_tags)
    deletion_candidates = [t for t in live_tests if t.get("name") not in expected_names]
    deletion_candidates.sort(key=lambda t: str(t.get("name", "")))

    if dry_run:
        typer.echo(f"Would sync {len(configs)} synthetic tests:\n")
        typer.echo(json.dumps(configs, indent=2))
        typer.echo("")
        typer.echo(f"Managed synthetics not present in code: {len(deletion_candidates)}")
        typer.echo(_dry_run_prune_summary(prune, len(deletion_candidates)))
        for test in deletion_candidates:
            typer.echo(f"  [{test['public_id']}] {test['name']}")
        return

    for config in configs:
        result = client.sync_synthetic(config)
        typer.echo(f"Synced: {result['name']} (public_id={result['public_id']})")

    typer.echo(f"\nSynced {len(configs)} synthetic tests to Datadog")

    # Re-read after sync in case updates changed tags or names.
    live_tests = client.list_synthetics(tags=managed_tags)
    deletion_candidates = [t for t in live_tests if t.get("name") not in expected_names]
    deletion_candidates.sort(key=lambda t: str(t.get("name", "")))
    typer.echo(f"Managed synthetics not present in code: {len(deletion_candidates)}")
    if not deletion_candidates:
        return

    for test in deletion_candidates:
        typer.echo(f"  [{test['public_id']}] {test['name']}")

    delete = _should_delete_candidates(prune)
    if delete is None:
        delete = typer.confirm("Delete these synthetic tests from Datadog?", default=False)

    if not delete:
        typer.echo(f"Skipped deletion (prune={prune.value}).")
        return

    for test in deletion_candidates:
        client.delete_synthetic(test["public_id"])
        typer.echo(f"Deleted: {test['name']} (public_id={test['public_id']})")


@synthetics_app.command("list")
def synthetics_list(
    name_filter: str | None = typer.Option(
        None,
        "--name",
        "-n",
        help="Filter synthetic tests by name (substring match).",
    ),
    managed_only: bool = typer.Option(
        False,
        "--managed",
        help="Only show synthetics managed by code (tagged 'managed-by:code').",
    ),
) -> None:
    """List synthetic tests from Datadog."""
    from devops.datadog.synthetics_client import DatadogSyntheticsClient  # noqa: PLC0415

    client = DatadogSyntheticsClient()
    tags = ["managed-by:code"] if managed_only else None
    tests = client.list_synthetics(tags=tags)

    if name_filter:
        tests = [t for t in tests if name_filter.lower() in t.get("name", "").lower()]

    typer.echo(f"Found {len(tests)} synthetic tests:\n")
    for t in tests:
        typer.echo(f"  [{t['public_id']}] {t['name']}")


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


def main() -> None:
    app()


if __name__ == "__main__":
    main()
