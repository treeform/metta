"""Kubernetes infrastructure monitors."""

from __future__ import annotations

from devops.datadog.monitors.monitor_model import (
    WEBHOOK_ALERTS,
    WEBHOOK_DISCORD,
    MonitorOptions,
    MonitorSpec,
    MonitorType,
)


def get_monitors() -> list[MonitorSpec]:
    return [
        deployment_replicas_monitor(),
        crashloopbackoff_monitor(),
        node_count_monitor(),
    ]


def deployment_replicas_monitor() -> MonitorSpec:
    """Monitor for k8s deployment replica availability.

    Uses min(last_10m) instead of avg(last_5m) so we only alert if replicas have
    been unavailable for the ENTIRE 10-minute window. Brief outages during node
    rotation (typically <2 minutes) won't trigger false alarms.

    Excludes PR and preview deployments.
    """
    tags = ", ".join(["!env:preview", "!env:experimental", "kube_cluster_name:main"])
    group_by = ", ".join(["kube_cluster_name", "kube_namespace", "kube_deployment"])
    return MonitorSpec(
        name="[Kubernetes] Deployment Replicas Down",
        type=MonitorType.QUERY_ALERT,
        query=(
            "min(last_10m):"
            "avg:kubernetes_state.deployment.replicas_desired{" + tags + "} by {" + group_by + "} - "
            "avg:kubernetes_state.deployment.replicas_available{" + tags + "} by {" + group_by + "}"
            " >= 1"
        ),
        message=(
            "Deployment {{kube_namespace.name}}/{{kube_deployment.name}} has had "
            "unavailable replicas for 10+ minutes.\n\n"
            f"{WEBHOOK_DISCORD}"
        ),
        priority=3,
        thresholds={"critical": 1},
        options=MonitorOptions(
            notify_no_data=False,
            renotify_interval=60,
            evaluation_delay=60,
            include_tags=True,
            new_group_delay=300,
        ),
    )


def crashloopbackoff_monitor() -> MonitorSpec:
    """Monitor for pods stuck in CrashLoopBackOff.

    Uses max(last_10m) so brief restarts don't trigger - only fires if a pod has
    been in CrashLoopBackOff for the entire 10-minute window.

    Excludes experimental/preview pods plus monitoring namespace,
    skypilot-monitor, pr-similarity-cache, and PR deployments.
    """
    monitor_tags = ", ".join(
        [
            "!env:experimental",
            "!kube_namespace:monitoring",
            "!env:preview",
            "!pod_name:skypilot-monitor*",
            "!pod_name:pr-similarity-cache-*",
            "!pod_name:observatory-pr-*",
            "!pod_name:softmax-com-pr-*",
        ]
    )
    return MonitorSpec(
        name="[Kubernetes] CrashLoopBackOff Pod",
        type=MonitorType.QUERY_ALERT,
        query=(
            "max(last_10m):default_zero("
            "max:kubernetes_state.container.status_report.count.waiting{"
            "reason:crashloopbackoff, " + monitor_tags + "} by {kube_cluster_name,kube_namespace,pod_name}"
            ") >= 1"
        ),
        message=(
            "{{#is_alert}}\n"
            "{{pod_name.name}} in {{kube_namespace.name}} is in CrashLoopBackOff\n"
            "{{/is_alert}}\n"
            "{{#is_recovery}}\n"
            "{{pod_name.name}} recovered\n"
            "{{/is_recovery}}\n\n"
            f"{WEBHOOK_ALERTS}"
        ),
        priority=2,
        thresholds={"critical": 1},
        options=MonitorOptions(
            notify_no_data=False,
            notify_audit=True,
            include_tags=False,
            new_group_delay=60,
            require_full_window=False,
        ),
    )


def node_count_monitor() -> MonitorSpec:
    """Monitor for excessive node count (cost protection).

    Alerts if average node count over the last day exceeds 200, which usually
    indicates runaway orchestrator scaling.
    """
    return MonitorSpec(
        name="[Kubernetes] Too Many Nodes",
        type=MonitorType.QUERY_ALERT,
        query="avg(last_1d):avg:kubernetes_state.node.count{kube_cluster_name:main} > 200",
        message=(
            "{{value}} nodes running. Investigate with `kubectl get nodes`, etc.\n\n"
            "Hint: likely caused by orchestrator; check running evals in observatory.\n\n"
            f"{WEBHOOK_DISCORD}"
        ),
        priority=2,
        thresholds={"critical": 200},
        options=MonitorOptions(
            notify_no_data=False,
            include_tags=False,
            new_host_delay=300,
        ),
    )
