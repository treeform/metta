from __future__ import annotations

import logging
import os

from datadog_api_client import Configuration
from softmax_common.aws.secrets_manager import get_secretsmanager_secret

from metta.common.datadog.config import datadog_config

logger = logging.getLogger(__name__)


class DatadogBaseClient:
    def __init__(self):
        self._configuration = self._build_configuration()

    def _build_configuration(self) -> Configuration:
        configuration = Configuration()
        configuration.server_variables["site"] = os.environ.get("DD_SITE", datadog_config.DD_SITE)

        api_key = self._get_api_key()
        app_key = self._get_app_key()

        if not api_key:
            raise RuntimeError("Missing Datadog API key (set DD_API_KEY or datadog/api-key in Secrets Manager)")
        if not app_key:
            raise RuntimeError("Missing Datadog app key (set DD_APP_KEY or datadog/app-key in Secrets Manager)")

        configuration.api_key["apiKeyAuth"] = api_key
        configuration.api_key["appKeyAuth"] = app_key
        return configuration

    def _get_api_key(self) -> str | None:
        return os.environ.get("DD_API_KEY") or get_secretsmanager_secret("datadog/api-key", require_exists=False)

    def _get_app_key(self) -> str | None:
        return os.environ.get("DD_APP_KEY") or get_secretsmanager_secret("datadog/app-key", require_exists=False)
