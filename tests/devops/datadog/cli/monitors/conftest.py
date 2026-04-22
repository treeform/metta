from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def _block_datadog_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject fake DD keys so real auth (env or AWS Secrets Manager) is never used.

    This code is already mocked in the tests, but this provides an extra safety net in case of refactorings.

    _build_configuration reads DD_API_KEY/DD_APP_KEY first, before Secrets Manager.
    Fake values pass the "not empty" check but will 403 on any real API call.
    """
    monkeypatch.setenv("DD_API_KEY", "fake-api-key-for-tests")
    monkeypatch.setenv("DD_APP_KEY", "fake-app-key-for-tests")
    # Also block Secrets Manager in case env vars stop being checked first.
    monkeypatch.setattr(
        "devops.datadog.base_client.get_secretsmanager_secret",
        lambda *a, **kw: None,
    )


@pytest.fixture()
def monitors_api():
    mock_api = MagicMock()
    mock_api_client = MagicMock()
    mock_api_client.__enter__ = MagicMock(return_value=mock_api_client)
    mock_api_client.__exit__ = MagicMock(return_value=False)

    with (
        patch("devops.datadog.monitors.client.ApiClient", return_value=mock_api_client),
        patch("devops.datadog.monitors.client.MonitorsApi", return_value=mock_api),
        patch("devops.datadog.base_client.DatadogBaseClient._build_configuration"),
    ):
        yield mock_api


@pytest.fixture()
def monitor_configs():
    """Mock for get_all_monitor_configs. Set .return_value in each test."""
    mock = MagicMock()
    with (
        patch("devops.datadog.cli.monitors.get_all_monitor_configs", mock),
        patch("devops.datadog.monitors.get_all_monitor_configs", mock),
    ):
        yield mock
