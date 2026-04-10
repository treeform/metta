from __future__ import annotations

import logging
from typing import Any

from datadog_api_client import ApiClient
from datadog_api_client.v1.api.synthetics_api import SyntheticsApi
from datadog_api_client.v1.model.synthetics_api_test import SyntheticsAPITest
from datadog_api_client.v1.model.synthetics_api_test_config import SyntheticsAPITestConfig
from datadog_api_client.v1.model.synthetics_api_test_type import SyntheticsAPITestType
from datadog_api_client.v1.model.synthetics_assertion_target import SyntheticsAssertionTarget
from datadog_api_client.v1.model.synthetics_assertion_type import SyntheticsAssertionType
from datadog_api_client.v1.model.synthetics_delete_tests_payload import SyntheticsDeleteTestsPayload
from datadog_api_client.v1.model.synthetics_test_details_sub_type import SyntheticsTestDetailsSubType
from datadog_api_client.v1.model.synthetics_test_options import SyntheticsTestOptions
from datadog_api_client.v1.model.synthetics_test_options_retry import SyntheticsTestOptionsRetry
from datadog_api_client.v1.model.synthetics_test_pause_status import SyntheticsTestPauseStatus
from datadog_api_client.v1.model.synthetics_test_request import SyntheticsTestRequest

from devops.datadog.base_client import DatadogBaseClient

logger = logging.getLogger(__name__)

_STATUS_MAP = {
    "live": SyntheticsTestPauseStatus("live"),
    "paused": SyntheticsTestPauseStatus("paused"),
}


# Assertion type string → SDK enum value
_ASSERTION_TYPE_MAP = {
    "statusCode": SyntheticsAssertionType("statusCode"),
    "body": SyntheticsAssertionType("body"),
    "header": SyntheticsAssertionType("header"),
    "responseTime": SyntheticsAssertionType("responseTime"),
    "jsonPath": SyntheticsAssertionType("jsonPath"),
}


class DatadogSyntheticsClient(DatadogBaseClient):
    """Client to interact with Datadog Synthetic Tests (API Tests only)."""

    def list_synthetics(self, tags: list[str] | None = None) -> list[dict[str, Any]]:
        """List all synthetic API tests, optionally filtering by tags.

        The Datadog API doesn't support server-side tag filtering for synthetics,
        so we filter client-side.
        """
        with ApiClient(self._configuration) as client:
            api = SyntheticsApi(client)
            response = api.list_tests()
            tests = [t.to_dict() for t in response.tests]
        if tags:
            tests = [t for t in tests if all(tag in t.get("tags", []) for tag in tags)]
        return tests

    def get_synthetic(self, public_id: str) -> dict[str, Any] | None:
        with ApiClient(self._configuration) as client:
            api = SyntheticsApi(client)
            test = api.get_api_test(public_id)
            return test.to_dict()

    def create_synthetic(self, config: dict[str, Any]) -> dict[str, Any]:
        with ApiClient(self._configuration) as client:
            api = SyntheticsApi(client)
            test = api.create_synthetics_api_test(body=self._build_synthetic(config))
            logger.info("Created synthetic: %s (public_id=%s)", test.name, test.public_id)
            return test.to_dict()

    def update_synthetic(self, public_id: str, config: dict[str, Any]) -> dict[str, Any]:
        with ApiClient(self._configuration) as client:
            api = SyntheticsApi(client)
            test = api.update_api_test(public_id, body=self._build_synthetic(config))
            logger.info("Updated synthetic: %s (public_id=%s)", test.name, test.public_id)
            return test.to_dict()

    def find_synthetic_by_name(self, name: str) -> dict[str, Any] | None:
        tests = self.list_synthetics()
        for t in tests:
            if t.get("name") == name:
                return t
        return None

    def delete_synthetic(self, public_id: str) -> None:
        with ApiClient(self._configuration) as client:
            api = SyntheticsApi(client)
            api.delete_tests(body=SyntheticsDeleteTestsPayload(public_ids=[public_id]))
            logger.info("Deleted synthetic: %s", public_id)

    def sync_synthetic(self, config: dict[str, Any]) -> dict[str, Any]:
        """Create or update a synthetic test by name."""
        name = config["name"]
        existing = self.find_synthetic_by_name(name)
        if existing:
            logger.info("Synthetic '%s' exists (public_id=%s), updating...", name, existing["public_id"])
            return self.update_synthetic(existing["public_id"], config)
        logger.info("Synthetic '%s' not found, creating...", name)
        return self.create_synthetic(config)

    def _build_synthetic(self, config: dict[str, Any]) -> SyntheticsAPITest:
        """Convert our dict format to the SDK's SyntheticsAPITest model."""
        req = config["request"]
        request = SyntheticsTestRequest(
            method=req["method"],
            url=req["url"],
            **({"headers": req["headers"]} if req.get("headers") else {}),
        )

        assertions = [self._build_assertion(a) for a in config["assertions"]]

        opts = config.get("options", {})
        options = SyntheticsTestOptions(
            tick_every=opts.get("tick_every", 300),
            min_failure_duration=opts.get("min_failure_duration", 0),
            min_location_failed=opts.get("min_location_failed", 2),
            follow_redirects=opts.get("follow_redirects", True),
            monitor_priority=opts.get("monitor_priority", 3),
            retry=SyntheticsTestOptionsRetry(
                count=opts.get("retry_count", 1),
                interval=opts.get("retry_interval", 500.0),
            ),
        )

        status_str = config.get("status", "live")
        status = _STATUS_MAP.get(status_str, _STATUS_MAP["live"])

        return SyntheticsAPITest(
            name=config["name"],
            type=SyntheticsAPITestType("api"),
            subtype=SyntheticsTestDetailsSubType("http"),  # type: ignore[arg-type]  # SDK typing
            config=SyntheticsAPITestConfig(
                request=request,
                assertions=assertions,  # type: ignore[arg-type]  # SDK union type is overly strict
            ),
            locations=config.get("locations", ["aws:us-east-1", "aws:eu-west-1"]),
            tags=config.get("tags", []),
            message=config.get("message", ""),
            options=options,
            status=status,
        )

    @staticmethod
    def _build_assertion(assertion: dict[str, Any]) -> SyntheticsAssertionTarget:
        assertion_type = _ASSERTION_TYPE_MAP[assertion["type"]]
        target_args = {
            "type": assertion_type,
            "operator": assertion["operator"],
            "target": assertion["target"],
        }

        # Include optional jsonPath fields if present
        if "json_path" in assertion:
            target_args["property"] = assertion["json_path"]
        if "target_json_path" in assertion:
            target_args["targetjsonpath"] = assertion["target_json_path"]
        return SyntheticsAssertionTarget(**target_args)
