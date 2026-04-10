from __future__ import annotations

import logging
from typing import Iterable

from datadog_api_client import ApiClient
from datadog_api_client.v1.api.service_checks_api import ServiceChecksApi
from datadog_api_client.v1.model.service_checks import ServiceChecks
from datadog_api_client.v2.api.metrics_api import MetricsApi
from datadog_api_client.v2.model.metric_payload import MetricPayload

from devops.datadog.base_client import DatadogBaseClient
from devops.datadog.models import MetricSample, ServiceCheckSample

logger = logging.getLogger(__name__)


class DatadogMetricsClient(DatadogBaseClient):
    """Thin wrapper that submits MetricSample batches to Datadog."""

    def submit(self, samples: Iterable[MetricSample]) -> None:
        series = [sample.to_series() for sample in samples]
        if not series:
            logger.info("No metrics to submit.")
            return

        # Log metric names for debugging
        metric_names = [s.metric for s in series]
        logger.info(
            "Submitting metrics to Datadog (site=%s): %s",
            self._configuration.server_variables.get("site", "unknown"),
            ", ".join(metric_names),
        )

        payload = MetricPayload(series=series)
        try:
            with ApiClient(self._configuration) as api_client:
                response = MetricsApi(api_client).submit_metrics(body=payload)
                logger.info("Submitted %s metrics to Datadog successfully", len(series))
                if hasattr(response, "data") and response.data:
                    logger.debug("Datadog response: %s", response.data)
        except Exception as e:
            logger.error("Failed to submit metrics to Datadog: %s", e, exc_info=True)
            raise

    def submit_service_checks(self, samples: Iterable[ServiceCheckSample]) -> None:
        checks = [sample.to_service_check() for sample in samples]
        if not checks:
            logger.info("No service checks to submit.")
            return

        check_names = [check.check for check in checks]
        logger.info(
            "Submitting service checks to Datadog (site=%s): %s",
            self._configuration.server_variables.get("site", "unknown"),
            ", ".join(check_names),
        )

        payload = ServiceChecks(checks)
        try:
            with ApiClient(self._configuration) as api_client:
                response = ServiceChecksApi(api_client).submit_service_check(body=payload)
                logger.info("Submitted %s service checks to Datadog successfully", len(checks))
                if hasattr(response, "errors") and response.errors:
                    logger.warning("Datadog service check response errors: %s", response.errors)
        except Exception as e:
            logger.error("Failed to submit service checks to Datadog: %s", e, exc_info=True)
            raise
