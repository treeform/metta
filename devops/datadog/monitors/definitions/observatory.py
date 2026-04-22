"""Observatory API monitors."""

from __future__ import annotations

from devops.datadog.monitors.monitor_model import WEBHOOK_ALERTS, MonitorOptions, MonitorSpec, MonitorType
from devops.datadog.status_page import COMPONENT_API, STATUS_PAGE_ID, StatusPageMapping

OBSERVATORY_API_METRIC_FILTER = "service:observatory-backend,env:production"
OBSERVATORY_API_5XX_FILTER = f"{OBSERVATORY_API_METRIC_FILTER},http.status_code:5*"


def get_monitors() -> list[MonitorSpec]:
    return [
        api_5xx_density_monitor(),
        api_reachability_drop_monitor(),
    ]


def api_5xx_density_monitor() -> MonitorSpec:
    """Monitor for sustained high 5xx density on observatory API traffic."""
    return MonitorSpec(
        name="[Observatory API] High 5xx Density",
        type=MonitorType.QUERY_ALERT,
        query=(
            "sum(last_10m):("
            f"sum:http.server.request.count{{{OBSERVATORY_API_5XX_FILTER}}}.as_count() / "
            f"sum:http.server.request.count{{{OBSERVATORY_API_METRIC_FILTER}}}.as_count()"
            ") * 100 > 5"
        ),
        message=(
            "{{value}}% of observatory API requests are returning 5xx over the last 10 minutes.\n\n"
            "This usually means user-visible API failures and can include DNS/routing fallout.\n\n"
            "Check:\n"
            "- Stable Runner V2 dashboard (Episode + Job Runtime Health)\n"
            "- observatory-backend logs for 5xx spikes\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:observatory-backend"],
        priority=2,
        thresholds={"critical": 5},
        options=MonitorOptions(
            notify_no_data=True,
            no_data_timeframe=10,
            renotify_interval=30,
            include_tags=False,
            require_full_window=True,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_API),
    )


def api_reachability_drop_monitor() -> MonitorSpec:
    """Monitor for sudden drop in observatory API traffic (possible DNS/routing outage)."""
    return MonitorSpec(
        name="[Observatory API] Reachability Drop",
        type=MonitorType.QUERY_ALERT,
        query=f"sum(last_10m):sum:http.server.request.count{{{OBSERVATORY_API_METRIC_FILTER}}}.as_count() < 5",
        message=(
            "Only {{value}} observatory API requests were seen in the last 10 minutes.\n\n"
            "If this is unexpected, investigate DNS and edge routing for api.observatory.softmax-research.net.\n\n"
            "Check:\n"
            "- DNS resolution for api.observatory.softmax-research.net\n"
            "- Ingress / load balancer health\n"
            "- Recent deploys or network changes\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        tags=["service:observatory-backend"],
        priority=2,
        thresholds={"critical": 5},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=30,
            include_tags=False,
            require_full_window=True,
        ),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_API),
    )
