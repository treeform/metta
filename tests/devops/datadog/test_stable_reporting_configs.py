from __future__ import annotations

from collections import Counter

from devops.datadog.monitors import get_all_monitor_configs
from devops.datadog.monitors.definitions.k8s import crashloopbackoff_monitor
from devops.datadog.monitors.definitions.observatory import api_5xx_density_monitor, api_reachability_drop_monitor
from devops.datadog.monitors.definitions.stable import (
    STABLE_FAILED_SERVICE_CHECK_LAST_COUNT,
    STABLE_STALE_QUERY_LOOKBACK,
)
from devops.datadog.monitors.definitions.tournament import (
    LATEST_COMPAT_VERSION,
    TOURNAMENT_EPISODE_RECORDING_FAILURES_MONITOR_NAME,
    dispatch_activity_drop_monitor,
    episode_recording_failures_monitor,
    latest_compat_runner_stale_monitor,
    oldest_pending_job_monitor,
    unscored_completed_matches_monitor,
)
from devops.datadog.monitors.monitor_model import WEBHOOK_ALERTS, WEBHOOK_DISCORD, WEBHOOK_ONCALL
from devops.stable.stable_check_metrics import (
    STABLE_CHECK_COMPLETED_AT_METRIC,
    STABLE_CHECK_EFFECTIVE_STATUS_SERVICE_CHECK,
)


def test_episode_recording_failures_monitor_config() -> None:
    config = episode_recording_failures_monitor().to_dict()
    assert config["name"] == TOURNAMENT_EPISODE_RECORDING_FAILURES_MONITOR_NAME
    assert config["type"] == "log alert"
    assert "service:k8s-event-processor" in config["query"]
    assert "env:production" in config["query"]
    assert "Failed to record episode for job" in config["query"]
    assert '.last("5m") > 3' in config["query"]
    assert config["priority"] == 2
    assert config["thresholds"]["critical"] == 3
    assert WEBHOOK_ALERTS in config["message"]


def test_observatory_api_monitors_config() -> None:
    error_density = api_5xx_density_monitor().to_dict()
    assert error_density["type"] == "query alert"
    assert "http.server.request.count" in error_density["query"]
    assert "http.status_code:5*" in error_density["query"]
    assert "service:observatory-backend,env:production" in error_density["query"]
    assert error_density["thresholds"]["critical"] == 5
    assert WEBHOOK_ALERTS in error_density["message"]

    reachability = api_reachability_drop_monitor().to_dict()
    assert reachability["type"] == "query alert"
    assert "http.server.request.count" in reachability["query"]
    assert "service:observatory-backend,env:production" in reachability["query"]
    assert "< 5" in reachability["query"]
    assert reachability["thresholds"]["critical"] == 5
    assert WEBHOOK_ALERTS in reachability["message"]


def test_k8s_crashloopbackoff_monitor_pages_on_call() -> None:
    config = crashloopbackoff_monitor().to_dict()
    assert config["type"] == "query alert"
    assert "reason:crashloopbackoff" in config["query"]
    assert "!env:experimental" in config["query"]
    assert "!kube_namespace:monitoring" in config["query"]
    assert WEBHOOK_DISCORD in config["message"]
    assert WEBHOOK_ONCALL in config["message"]


def test_tournament_progress_monitors_config() -> None:
    dispatch_drop = dispatch_activity_drop_monitor().to_dict()
    assert dispatch_drop["type"] == "query alert"
    assert "to_status:dispatched" in dispatch_drop["query"]
    assert "service:observatory-backend,env:production,job_type:episode" in dispatch_drop["query"]
    assert dispatch_drop["thresholds"]["critical"] == 1
    assert WEBHOOK_ALERTS in dispatch_drop["message"]

    unscored = unscored_completed_matches_monitor().to_dict()
    assert unscored["type"] == "query alert"
    assert "tournament.unscored_completed_matches" in unscored["query"]
    assert unscored["thresholds"]["critical"] == 80
    assert WEBHOOK_ALERTS in unscored["message"]

    compat = latest_compat_runner_stale_monitor().to_dict()
    assert compat["type"] == "query alert"
    assert "to_status:running" in compat["query"]
    assert f"compat_version:{LATEST_COMPAT_VERSION}" in compat["query"]
    assert compat["thresholds"]["critical"] == 1
    assert WEBHOOK_ALERTS in compat["message"]


def test_oldest_pending_job_monitor_config() -> None:
    config = oldest_pending_job_monitor().to_dict()
    assert config["name"] == "[Tournament] Oldest Pending Job Age"
    assert config["type"] == "query alert"
    assert "job.oldest_pending_age" in config["query"]
    assert "service:observatory-backend,env:production,job_type:episode" in config["query"]
    assert config["thresholds"]["critical"] == 900
    assert config["thresholds"]["warning"] == 600
    assert WEBHOOK_ALERTS in config["message"]


def test_monitor_names_are_unique() -> None:
    configs = get_all_monitor_configs()
    counts = Counter(config["name"] for config in configs)
    duplicates = {name: count for name, count in counts.items() if count > 1}
    assert not duplicates, f"Duplicate monitor names found: {duplicates}"


def test_standard_tags_injected() -> None:
    configs = get_all_monitor_configs()
    for config in configs:
        assert "env:production" in config["tags"], f"{config['name']} missing env:production"
        assert "managed-by:code" in config["tags"], f"{config['name']} missing managed-by:code"
        assert "team:infra" in config["tags"], f"{config['name']} missing team:infra"


def test_env_tag_parameterized() -> None:
    configs = get_all_monitor_configs(env="preview")
    for config in configs:
        assert "env:preview" in config["tags"], f"{config['name']} missing env:preview"
        assert "env:production" not in config["tags"], f"{config['name']} still has env:production"


def test_stable_grouped_monitors() -> None:
    configs = get_all_monitor_configs()
    stable_configs = [config for config in configs if config["name"].startswith("[Stable] ")]
    assert len(stable_configs) == 2

    for config in stable_configs:
        assert "env:production" in config["tags"]
        assert "scope:testing" in config["tags"]
        assert "managed-by:code" in config["tags"]
        assert WEBHOOK_ALERTS in config["message"]

    stale_monitor = next(config for config in stable_configs if "Stale" in config["name"])
    assert stale_monitor["name"] == "[Stable] Stale CI Job (28h)"
    assert stale_monitor["type"] == "query alert"
    assert f"avg({STABLE_STALE_QUERY_LOOKBACK})" in stale_monitor["query"]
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
    assert f".last({STABLE_FAILED_SERVICE_CHECK_LAST_COUNT}).count_by_status()" in failed_monitor["query"]
    assert '.by("job")' in failed_monitor["query"]
    assert "lifecycle:active" in failed_monitor["query"]
    assert "!check_group:internal_training_heavy" in failed_monitor["query"]
