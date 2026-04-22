"""Stable runner CI monitors."""

from __future__ import annotations

from devops.datadog.monitors.monitor_model import WEBHOOK_ALERTS, MonitorOptions, MonitorSpec, MonitorType
from devops.stable.stable_check_metrics import (
    STABLE_CHECK_COMPLETED_AT_METRIC,
    STABLE_CHECK_EFFECTIVE_STATUS_SERVICE_CHECK,
)

STABLE_STALE_HOURS = 28
STABLE_STALE_QUERY_LOOKBACK = f"last_{STABLE_STALE_HOURS}h"
STABLE_FAILED_SERVICE_CHECK_LAST_COUNT = 1


def get_monitors() -> list[MonitorSpec]:
    return [
        stale_grouped_monitor(),
        failed_grouped_monitor(),
    ]


def stale_grouped_monitor() -> MonitorSpec:
    """Single grouped monitor for all active stable-check jobs.

    Fires one alert group per job tag when no completed_at metric has been
    reported in the last 28h. Filters to lifecycle:active and excludes
    internal_training_heavy (nightly-only jobs that are not expected to run
    continuously).
    """
    return MonitorSpec(
        name="[Stable] Stale CI Job (28h)",
        type=MonitorType.QUERY_ALERT,
        query=(
            f"avg({STABLE_STALE_QUERY_LOOKBACK}):"
            f"default_zero(avg:{STABLE_CHECK_COMPLETED_AT_METRIC}"
            f"{{lifecycle:active,!check_group:internal_training_heavy}} by {{job}}) < 1"
        ),
        # {{{{job.name}}}} → Datadog template variable {{job.name}} after f-string escaping
        message=(
            f"No stable run reported for `{{{{job.name}}}}` in the last {STABLE_STALE_HOURS} hours.\n\n"
            f"Note: new jobs won't alert until their first completed run emits a metric.\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:stable-runner", "scope:testing"],
        priority=3,
        thresholds={"critical": 1},
        options=MonitorOptions(
            notify_no_data=False,
            require_full_window=False,
            renotify_interval=120,
            include_tags=True,
        ),
    )


def failed_grouped_monitor() -> MonitorSpec:
    """Single grouped service-check monitor for all active stable-check jobs.

    Fires one alert group per job tag when the latest effective status is
    CRITICAL. Filters to lifecycle:active (excludes quarantined/not_implemented
    jobs) and excludes internal_training_heavy jobs.
    """
    return MonitorSpec(
        name="[Stable] Latest Failed CI Job",
        type=MonitorType.SERVICE_CHECK,
        query=(
            f'"{STABLE_CHECK_EFFECTIVE_STATUS_SERVICE_CHECK}"'
            f'.over("lifecycle:active,!check_group:internal_training_heavy").by("job")'
            f".last({STABLE_FAILED_SERVICE_CHECK_LAST_COUNT}).count_by_status()"
        ),
        # {{{{job.name}}}} → Datadog template variable {{job.name}} after f-string escaping
        message=f"Latest stable run for `{{{{job.name}}}}` is failed.\n\n{WEBHOOK_ALERTS}",
        tags=["service:stable-runner", "scope:testing"],
        priority=2,
        thresholds={"critical": 1},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=120,
            include_tags=True,
        ),
    )
