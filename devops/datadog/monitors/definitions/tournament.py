"""Tournament and episode job monitors."""

from __future__ import annotations

from devops.datadog.monitors.monitor_model import (
    WEBHOOK_ALERTS,
    WEBHOOK_DISCORD,
    MonitorOptions,
    MonitorSpec,
    MonitorType,
)
from devops.datadog.status_page import (
    COMPONENT_EPISODE_RECORDING,
    COMPONENT_MATCH_PROCESSING,
    COMPONENT_MATCH_QUEUE,
    COMPONENT_SCORING,
    STATUS_PAGE_ID,
    StatusPageMapping,
)
from metta.common.compat_version import get_compat_version

TOURNAMENT_EPISODE_METRIC_FILTER = "service:observatory-backend,env:production,job_type:episode"
TOURNAMENT_EPISODE_RECORDING_FAILURES_MONITOR_NAME = "[Tournament] Episode Recording Failures"

LATEST_COMPAT_VERSION = get_compat_version()


def get_monitors() -> list[MonitorSpec]:
    return [
        job_queue_buildup_monitor(),
        job_failure_rate_monitor(),
        job_config_error_monitor(),
        job_total_failure_rate_monitor(),
        dispatch_activity_drop_monitor(),
        unscored_completed_matches_monitor(),
        latest_compat_runner_stale_monitor(),
        job_daily_cost_monitor(),
        episode_recording_failures_monitor(),
        episode_length_spike_monitor(),
        oldest_pending_job_monitor(),
    ]


def job_queue_buildup_monitor() -> MonitorSpec:
    """Monitor for job queue buildup approaching backpressure limit.

    Alerts when outstanding jobs (pending + dispatched + running) are building up,
    indicating the system can't process jobs fast enough. Backpressure kicks in at 300.
    """
    return MonitorSpec(
        name="[Tournament] Job Queue Buildup",
        type=MonitorType.QUERY_ALERT,
        query=f"avg(last_5m):sum:job.outstanding_count{{{TOURNAMENT_EPISODE_METRIC_FILTER}}} > 280",
        message=(
            "{{value}} outstanding jobs (limit: 300). Jobs may be processing slowly or failing.\n\n"
            "Check: https://observatory.softmax-research.net/episode-jobs\n\n"
            f"{WEBHOOK_DISCORD}"
        ),
        tags=["service:tournament"],
        priority=3,
        thresholds={"critical": 280},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=30,
            include_tags=False,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_MATCH_QUEUE),
    )


def job_failure_rate_monitor() -> MonitorSpec:
    """Monitor for high job failure rate (infrastructure/lifecycle errors only).

    Alerts when the rate of job failures is elevated, indicating systematic issues
    with infrastructure (OOM, timeouts, pod issues, etc). Excludes policy errors
    (policy spawn/registration failures) which are user errors, not infra issues.
    """
    return MonitorSpec(
        name="[Tournament] High Job Failure Rate (Infrastructure)",
        type=MonitorType.QUERY_ALERT,
        query=(
            f"sum(last_15m):sum:job.state_transition{{"
            f"to_status:failed,!error_type:policy_error,!error_type:config_error,{TOURNAMENT_EPISODE_METRIC_FILTER}"
            f"}}.as_count() > 20"
        ),
        message=(
            "{{value}} infrastructure job failures in the last 15 minutes (excludes policy and config errors).\n\n"
            "Check error types in Datadog or: https://observatory.softmax-research.net/episode-jobs?status=failed\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 20},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            include_tags=False,
        ),
    )


def job_config_error_monitor() -> MonitorSpec:
    """Monitor for config/validation errors indicating runner image is out of date."""
    return MonitorSpec(
        name="[Tournament] Config Validation Errors",
        type=MonitorType.QUERY_ALERT,
        query=(
            "sum(last_15m):sum:job.state_transition{"
            "to_status:failed,error_type:config_error,service:observatory-backend"
            "}.as_count() > 10"
        ),
        message=(
            "{{value}} config validation errors in the last 15 minutes.\n\n"
            "This usually means the episode-runner image is out of date and doesn't "
            "recognize new config fields. Rebuild and redeploy the runner image.\n\n"
            "Check: https://observatory.softmax-research.net/episode-jobs?status=failed\n\n"
            f"{WEBHOOK_DISCORD}"
        ),
        tags=["service:tournament"],
        priority=3,
        thresholds={"critical": 10},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            include_tags=False,
        ),
    )


def job_total_failure_rate_monitor() -> MonitorSpec:
    """Monitor for total job failure rate (all error types)."""
    return MonitorSpec(
        name="[Tournament] High Job Failure Rate",
        type=MonitorType.QUERY_ALERT,
        query="sum(last_15m):sum:job.state_transition{to_status:failed,service:observatory-backend}.as_count() > 50",
        message=(
            "{{value}} total job failures in the last 15 minutes (all error types).\n\n"
            "Check specific monitors for breakdown by error type (infra, config).\n\n"
            "Check: https://observatory.softmax-research.net/episode-jobs?status=failed\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=3,
        thresholds={"critical": 50},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            include_tags=False,
        ),
    )


def dispatch_activity_drop_monitor() -> MonitorSpec:
    """Monitor for no new job dispatch transitions over a sustained window."""
    return MonitorSpec(
        name="[Tournament] No Jobs Dispatched in 30m",
        type=MonitorType.QUERY_ALERT,
        query=(
            "sum(last_30m):"
            f"sum:job.state_transition{{to_status:dispatched,{TOURNAMENT_EPISODE_METRIC_FILTER}}}.as_count() < 1"
        ),
        message=(
            "No tournament jobs were dispatched in the last 30 minutes.\n\n"
            "This can indicate commissioner/scheduling stalls when tournaments should be active.\n\n"
            "Check:\n"
            "- Tournament commissioner logs\n"
            "- Active tournaments and queue state\n"
            "- https://observatory.softmax-research.net/tournaments\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 1},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            include_tags=False,
            require_full_window=True,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_MATCH_PROCESSING),
    )


def unscored_completed_matches_monitor() -> MonitorSpec:
    """Monitor for completed matches that remain unscored in commissioner sync."""
    return MonitorSpec(
        name="[Tournament] Completed Matches Waiting for Scores",
        type=MonitorType.QUERY_ALERT,
        query=(
            "avg(last_15m):max:tournament.unscored_completed_matches{service:observatory-backend,env:production} > 80"
        ),
        message=(
            "{{value}} completed matches still have unscored players.\n\n"
            "Jobs are finishing but leaderboard scores are not being populated in time.\n\n"
            "Check:\n"
            "- commissioner _sync_match_scores logs\n"
            "- episode metrics ingestion health\n"
            "- observatory DB lag\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 80, "warning": 50},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=30,
            include_tags=False,
            require_full_window=True,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_SCORING),
    )


def latest_compat_runner_stale_monitor() -> MonitorSpec:
    """Monitor for lack of jobs reaching running on latest compat image."""
    return MonitorSpec(
        name=f"[Tournament] No Running Jobs on compat-v{LATEST_COMPAT_VERSION} in 6h",
        type=MonitorType.QUERY_ALERT,
        query=(
            "sum(last_6h):"
            "sum:job.state_transition{"
            f"to_status:running,{TOURNAMENT_EPISODE_METRIC_FILTER},compat_version:{LATEST_COMPAT_VERSION}"
            "}.as_count() < 1"
        ),
        message=(
            f"No jobs reached running on compat-v{LATEST_COMPAT_VERSION} in the last 6 hours.\n\n"
            "This can indicate latest compat episode-runner image rollout/availability issues.\n\n"
            "Check:\n"
            "- episode-runner image tags in registry\n"
            "- season compat_version settings\n"
            "- config validation failures in episode jobs\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 1},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=120,
            include_tags=False,
            require_full_window=True,
        ),
    )


def job_daily_cost_monitor() -> MonitorSpec:
    """Monitor for daily job compute cost exceeding budget."""
    return MonitorSpec(
        name="[Tournament] Daily Job Cost",
        type=MonitorType.QUERY_ALERT,
        query=f"sum(last_1d):sum:job.cost{{{TOURNAMENT_EPISODE_METRIC_FILTER}}}.as_count() > 10000",
        message=(
            "${{value}} spent on job compute in the last 24 hours (limit: $10,000).\n\n"
            "Check:\n"
            "- Running evals: https://observatory.softmax-research.net/episode-jobs?status=running\n"
            "- Node count: `kubectl get nodes | wc -l`\n"
            "- Consider pausing tournaments if spend is unexpected\n\n"
            f"{WEBHOOK_DISCORD}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 10000, "warning": 8000},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            include_tags=False,
        ),
    )


def episode_recording_failures_monitor() -> MonitorSpec:
    """Monitor repeated episode recording failures in the event processor."""
    return MonitorSpec(
        name=TOURNAMENT_EPISODE_RECORDING_FAILURES_MONITOR_NAME,
        type=MonitorType.LOG_ALERT,
        query=(
            'logs("service:k8s-event-processor env:production \\"Failed to record episode for job\\"")'
            '.index("*").rollup("count").last("5m") > 3'
        ),
        message=(
            "k8s-event-processor failed to record episodes more than 3 times in 5 minutes.\n\n"
            'Check logs: service:k8s-event-processor "Failed to record episode for job"\n\n'
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 3},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60 * 24,  # 24h
            include_tags=False,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_EPISODE_RECORDING),
    )


def episode_length_spike_monitor() -> MonitorSpec:
    """Monitor for sustained episode-length spikes in episode jobs."""
    return MonitorSpec(
        name="[Tournament] Episode Length Spike",
        type=MonitorType.QUERY_ALERT,
        query="avg(last_10m):avg:episode.length{service:observatory-backend,env:production,job_type:episode} > 11000",
        message=(
            "Average episode length is {{value}} steps over the last 10 minutes.\n\n"
            "Normal baseline is ~8k-10k steps. A sustained spike can indicate environment or rollout regressions.\n\n"
            "Check: https://observatory.softmax-research.net/episode-jobs\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=3,
        thresholds={"critical": 11000},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            include_tags=False,
            require_full_window=True,
        ),
    )


def oldest_pending_job_monitor() -> MonitorSpec:
    """Monitor for jobs stuck in pending state too long.

    Alerts when the oldest pending job has been waiting more than 15 minutes,
    indicating dispatch stalls or resource exhaustion. Replaces the old
    outstanding_count monitors which couldn't distinguish burst scheduling
    from actual backlogs.
    """
    return MonitorSpec(
        name="[Tournament] Oldest Pending Job Age",
        type=MonitorType.QUERY_ALERT,
        query=f"max(last_5m):max:job.oldest_pending_age{{{TOURNAMENT_EPISODE_METRIC_FILTER}}} > 900",
        message=(
            "Oldest pending job has been waiting {{value}}s (>15 minutes).\n\n"
            "This indicates jobs are not being dispatched, unlike burst scheduling "
            "which is normal and self-resolving.\n\n"
            "Check:\n"
            "- K8s node availability / autoscaling\n"
            "- Job dispatcher health\n"
            "- https://observatory.softmax-research.net/episode-jobs?status=pending\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:tournament"],
        priority=2,
        thresholds={"critical": 900, "warning": 600},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=30,
            include_tags=False,
            require_full_window=True,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_MATCH_QUEUE),
    )
