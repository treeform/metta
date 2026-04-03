from __future__ import annotations

from collections import Counter

import devops.datadog.monitors as monitors
from devops.stable.stable_check_metrics import (
    STABLE_CHECK_COMPLETED_AT_METRIC,
    STABLE_CHECK_EFFECTIVE_STATUS_SERVICE_CHECK,
)


def test_episode_recording_failures_monitor_config() -> None:
    config = monitors.episode_recording_failures_monitor()
    assert config["name"] == monitors.TOURNAMENT_EPISODE_RECORDING_FAILURES_MONITOR_NAME
    assert config["type"] == "log alert"
    assert "service:k8s-event-processor" in config["query"]
    assert "env:production" in config["query"]
    assert "Failed to record episode for job" in config["query"]
    assert '.last("5m") > 3' in config["query"]
    assert config["priority"] == 2
    assert config["thresholds"]["critical"] == 3
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in config["message"]


def test_observatory_api_monitors_config() -> None:
    error_density = monitors.observatory_api_5xx_density_monitor()
    assert error_density["type"] == "query alert"
    assert "http.server.request.count" in error_density["query"]
    assert "http.status_code:5*" in error_density["query"]
    assert "service:observatory-backend,env:production" in error_density["query"]
    assert error_density["thresholds"]["critical"] == 5
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in error_density["message"]

    reachability = monitors.observatory_api_reachability_drop_monitor()
    assert reachability["type"] == "query alert"
    assert "http.server.request.count" in reachability["query"]
    assert "service:observatory-backend,env:production" in reachability["query"]
    assert "< 5" in reachability["query"]
    assert reachability["thresholds"]["critical"] == 5
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in reachability["message"]


def test_k8s_crashloopbackoff_monitor_pages_on_call() -> None:
    config = monitors.k8s_crashloopbackoff_monitor()
    assert config["type"] == "query alert"
    assert "reason:crashloopbackoff" in config["query"]
    assert "!env:experimental" in config["query"]
    assert "!kube_namespace:monitoring" in config["query"]
    assert monitors.WEBHOOK_DISCORD in config["message"]
    assert monitors.WEBHOOK_ONCALL in config["message"]


def test_tournament_progress_monitors_config() -> None:
    dispatch_drop = monitors.tournament_dispatch_activity_drop_monitor()
    assert dispatch_drop["type"] == "query alert"
    assert "to_status:dispatched" in dispatch_drop["query"]
    assert "service:observatory-backend,env:production,job_type:episode" in dispatch_drop["query"]
    assert dispatch_drop["thresholds"]["critical"] == 1
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in dispatch_drop["message"]

    dispatched_queue = monitors.job_dispatched_queue_stuck_monitor()
    assert dispatched_queue["type"] == "query alert"
    assert "job.outstanding_count" in dispatched_queue["query"]
    assert "status:dispatched" in dispatched_queue["query"]
    assert dispatched_queue["thresholds"]["critical"] == 100
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in dispatched_queue["message"]

    unscored = monitors.tournament_unscored_completed_matches_monitor()
    assert unscored["type"] == "query alert"
    assert "tournament.unscored_completed_matches" in unscored["query"]
    assert unscored["thresholds"]["critical"] == 80
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in unscored["message"]

    compat = monitors.latest_compat_runner_stale_monitor()
    assert compat["type"] == "query alert"
    assert "to_status:running" in compat["query"]
    assert f"compat_version:{monitors.LATEST_COMPAT_VERSION}" in compat["query"]
    assert compat["thresholds"]["critical"] == 1
    assert monitors.WEBHOOK_TOURNAMENT_ALERTS in compat["message"]


def test_monitor_names_are_unique() -> None:
    configs = monitors.get_all_monitor_configs()
    counts = Counter(config["name"] for config in configs)
    duplicates = {name: count for name, count in counts.items() if count > 1}
    assert not duplicates, f"Duplicate monitor names found: {duplicates}"


def test_standard_tags_injected() -> None:
    configs = monitors.get_all_monitor_configs()
    for config in configs:
        assert "env:production" in config["tags"], f"{config['name']} missing env:production"
        assert "managed-by:code" in config["tags"], f"{config['name']} missing managed-by:code"
        assert "team:infra" in config["tags"], f"{config['name']} missing team:infra"


def test_env_tag_parameterized() -> None:
    configs = monitors.get_all_monitor_configs(env="preview")
    for config in configs:
        assert "env:preview" in config["tags"], f"{config['name']} missing env:preview"
        assert "env:production" not in config["tags"], f"{config['name']} still has env:production"


def test_stable_grouped_monitors() -> None:
    configs = monitors.get_all_monitor_configs()
    stable_configs = [config for config in configs if config["name"].startswith("[Stable] ")]
    assert len(stable_configs) == 2

    for config in stable_configs:
        assert "env:production" in config["tags"]
        assert "scope:testing" in config["tags"]
        assert "managed-by:code" in config["tags"]
        assert monitors.WEBHOOK_STABLE_ALERTS in config["message"]

    stale_monitor = next(config for config in stable_configs if "Stale" in config["name"])
    assert stale_monitor["name"] == "[Stable] Stale CI Job (28h)"
    assert stale_monitor["type"] == "query alert"
    assert f"avg({monitors.STABLE_STALE_QUERY_LOOKBACK})" in stale_monitor["query"]
    assert "default_zero(" in stale_monitor["query"]
    assert STABLE_CHECK_COMPLETED_AT_METRIC in stale_monitor["query"]
    assert "lifecycle:active" in stale_monitor["query"]
    assert "!check_group:internal_training_heavy" in stale_monitor["query"]
    assert "by {job}" in stale_monitor["query"]
    assert stale_monitor["query"].endswith(" < 1")
    assert stale_monitor["thresholds"]["critical"] == 1
    assert stale_monitor["options"]["notify_no_data"] is False
    assert stale_monitor["options"]["require_full_window"] is False
    assert "no_data_timeframe" not in stale_monitor["options"]

    failed_monitor = next(config for config in stable_configs if "Failed" in config["name"])
    assert failed_monitor["name"] == "[Stable] Latest Failed CI Job"
    assert failed_monitor["type"] == "service check"
    assert STABLE_CHECK_EFFECTIVE_STATUS_SERVICE_CHECK in failed_monitor["query"]
    assert f".last({monitors.STABLE_FAILED_SERVICE_CHECK_LAST_COUNT}).count_by_status()" in failed_monitor["query"]
    assert '.by("job")' in failed_monitor["query"]
    assert "lifecycle:active" in failed_monitor["query"]
    assert "!check_group:internal_training_heavy" in failed_monitor["query"]
