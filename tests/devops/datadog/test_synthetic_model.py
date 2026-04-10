from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops.datadog.status_page import StatusPageMapping
from devops.datadog.synthetics.synthetic_model import (
    SyntheticAssertion,
    SyntheticAssertionType,
    SyntheticOptions,
    SyntheticRequest,
    SyntheticTest,
    synthetic_key_tag_for_name,
)


def _make_test(name: str = "Test Probe", **overrides: object) -> SyntheticTest:
    defaults: dict = {
        "name": name,
        "request": SyntheticRequest(url="https://example.com"),
        "assertions": [
            SyntheticAssertion(type=SyntheticAssertionType.STATUS_CODE, operator="is", target=200),
        ],
    }
    defaults.update(overrides)
    return SyntheticTest(**defaults)


def test_to_dict_injects_standard_tags() -> None:
    test = _make_test()
    d = test.to_dict()
    assert "env:production" in d["tags"]
    assert "managed-by:code" in d["tags"]
    assert "service:sentinel" in d["tags"]


def test_to_dict_injects_synthetic_key_tag() -> None:
    test = _make_test(name="[Sentinel] API Health")
    d = test.to_dict()
    assert "synthetic_key:sentinel_api_health" in d["tags"]


def test_to_dict_env_override() -> None:
    test = _make_test()
    d = test.to_dict(env="preview")
    assert "env:preview" in d["tags"]
    assert "env:production" not in d["tags"]


def test_to_dict_strips_existing_env_tag() -> None:
    test = _make_test(tags=["env:staging", "custom:tag"])
    d = test.to_dict(env="production")
    assert "env:staging" not in d["tags"]
    assert "env:production" in d["tags"]
    assert "custom:tag" in d["tags"]


def test_to_dict_does_not_duplicate_tags() -> None:
    test = _make_test(tags=["managed-by:code"])
    d = test.to_dict()
    assert d["tags"].count("managed-by:code") == 1


def test_to_dict_assertion_excludes_none_fields() -> None:
    test = _make_test(
        assertions=[
            SyntheticAssertion(type=SyntheticAssertionType.STATUS_CODE, operator="is", target=200),
        ],
    )
    d = test.to_dict()
    assertion = d["assertions"][0]
    assert "json_path" not in assertion
    assert "target_json_path" not in assertion


def test_to_dict_assertion_includes_json_path() -> None:
    test = _make_test(
        assertions=[
            SyntheticAssertion(
                type=SyntheticAssertionType.JSON_PATH,
                operator="is",
                target="connected",
                json_path="$.database",
            ),
        ],
    )
    d = test.to_dict()
    assertion = d["assertions"][0]
    assert assertion["json_path"] == "$.database"


def test_to_dict_request_serialization() -> None:
    test = _make_test()
    d = test.to_dict()
    assert d["request"]["method"] == "GET"
    assert d["request"]["url"] == "https://example.com"


def test_to_dict_options_defaults() -> None:
    test = _make_test()
    d = test.to_dict()
    opts = d["options"]
    assert opts["tick_every"] == 300
    assert opts["retry_count"] == 1
    assert opts["retry_interval"] == 500.0
    assert opts["min_location_failed"] == 2
    assert opts["follow_redirects"] is True
    assert opts["monitor_priority"] == 3


def test_to_dict_custom_options() -> None:
    test = _make_test(options=SyntheticOptions(tick_every=60, min_location_failed=1))
    d = test.to_dict()
    assert d["options"]["tick_every"] == 60
    assert d["options"]["min_location_failed"] == 1


def test_synthetic_key_tag_normalization() -> None:
    assert synthetic_key_tag_for_name("[Sentinel] API Health") == "synthetic_key:sentinel_api_health"
    assert synthetic_key_tag_for_name("Simple Test") == "synthetic_key:simple_test"
    assert synthetic_key_tag_for_name("  Leading/Trailing!  ") == "synthetic_key:leading_trailing"


def test_to_dict_does_not_mutate_original() -> None:
    test = _make_test(tags=["custom:tag"])
    original_tags = list(test.tags)
    test.to_dict()
    assert test.tags == original_tags


def test_default_locations() -> None:
    test = _make_test()
    d = test.to_dict()
    assert d["locations"] == ["aws:us-east-1", "aws:eu-west-1"]


def test_status_defaults_to_live() -> None:
    test = _make_test()
    d = test.to_dict()
    assert d["status"] == "live"


# -- StatusPageMapping tests --


def test_status_page_mapping_workflow_handle() -> None:
    mapping = StatusPageMapping(page_id="page-abc", component_id="comp-xyz")
    assert mapping.workflow_handle() == (
        '@workflow-monitor-status-page-automation(pageId="page-abc",componentId="comp-xyz")'
    )


def test_to_dict_injects_workflow_handle_into_empty_message() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    test = _make_test(status_page=mapping)
    d = test.to_dict()
    assert d["message"] == '@workflow-monitor-status-page-automation(pageId="p1",componentId="c1")'


def test_to_dict_appends_workflow_handle_to_existing_message() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    test = _make_test(message="Service is down", status_page=mapping)
    d = test.to_dict()
    assert d["message"].startswith("Service is down\n\n")
    assert '@workflow-monitor-status-page-automation(pageId="p1",componentId="c1")' in d["message"]


def test_to_dict_no_handle_when_status_page_is_none() -> None:
    test = _make_test()
    d = test.to_dict()
    assert d["message"] == ""


def test_to_dict_does_not_duplicate_workflow_handle() -> None:
    mapping = StatusPageMapping(page_id="p1", component_id="c1")
    handle = mapping.workflow_handle()
    test = _make_test(message=handle, status_page=mapping)
    d = test.to_dict()
    assert d["message"].count("@workflow-monitor-status-page-automation") == 1


def test_status_page_mapping_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        StatusPageMapping(page_id="p1", component_id="c1", extra="bad")
