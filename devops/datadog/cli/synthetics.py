"""CLI commands for Datadog synthetic test management."""

from __future__ import annotations

import json

import typer

from devops.datadog.cli.shared import PRUNE_OPTION, PruneMode, dry_run_prune_summary, should_delete_candidates

synthetics_app = typer.Typer(
    help="Manage Datadog synthetic tests as code",
    no_args_is_help=True,
)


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
        typer.echo(dry_run_prune_summary(prune, len(deletion_candidates)))
        for test in deletion_candidates:
            typer.echo(f"  [{test['public_id']}] {test['name']}")
        return

    for config in configs:
        result = client.sync_synthetic(config)
        typer.echo(f"Synced: {result['name']} (public_id={result['public_id']})")

    typer.echo(f"\nSynced {len(configs)} synthetic tests to Datadog")

    live_tests = client.list_synthetics(tags=managed_tags)
    deletion_candidates = [t for t in live_tests if t.get("name") not in expected_names]
    deletion_candidates.sort(key=lambda t: str(t.get("name", "")))
    typer.echo(f"Managed synthetics not present in code: {len(deletion_candidates)}")
    if not deletion_candidates:
        return

    for test in deletion_candidates:
        typer.echo(f"  [{test['public_id']}] {test['name']}")

    delete = should_delete_candidates(prune)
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
