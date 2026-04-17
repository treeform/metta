from __future__ import annotations

from devops.datadog.workflows.sync_notifications import (
    SPEC_COMPARE_KEYS,
    _build_payload,
    _format_spec_diff,
    _make_embed_body,
    _make_spec,
    _specs_match,
)

WEBHOOK = "https://hooks.example.com/test"


def test_make_spec_structure() -> None:
    spec = _make_spec("my-handle", '{"embeds": []}', WEBHOOK)
    assert spec["handle"] == "my-handle"
    assert len(spec["triggers"]) == 1
    assert len(spec["steps"]) == 2
    assert spec["steps"][0]["name"] == "Lookup_assignee"
    assert spec["steps"][1]["name"] == "Post_to_Discord"


def test_make_spec_uses_webhook_url() -> None:
    spec = _make_spec("h", "{}", WEBHOOK)
    post_step = spec["steps"][1]
    url_param = next(p for p in post_step["parameters"] if p["name"] == "url")
    assert url_param["value"] == WEBHOOK


def test_make_embed_body_bold_field() -> None:
    body = _make_embed_body("desc", [("Priority", "P1", True)])
    assert '"value": "**P1**"' in body


def test_make_embed_body_plain_field() -> None:
    body = _make_embed_body("desc", [("Status", "Open", False)])
    assert '"value": "Open"' in body
    assert "**Open**" not in body


def test_make_embed_body_multiple_fields() -> None:
    fields = [("A", "1", False), ("B", "2", True), ("C", "3", False)]
    body = _make_embed_body("desc", fields)
    assert body.count('"inline": true') == 3


def test_build_payload_without_id() -> None:
    wf = {"name": "Test", "handle": "test-handle", "description": "desc", "fields": []}
    payload = _build_payload(wf, WEBHOOK)
    assert "id" not in payload["data"]
    assert payload["data"]["type"] == "workflows"
    assert payload["data"]["attributes"]["name"] == "Test"
    assert payload["data"]["attributes"]["published"] is True
    assert "managed-by:code" in payload["data"]["attributes"]["tags"]


def test_build_payload_with_id() -> None:
    wf = {"name": "Test", "handle": "test-handle", "description": "desc", "fields": []}
    payload = _build_payload(wf, WEBHOOK, workflow_id="abc-123")
    assert payload["data"]["id"] == "abc-123"


def test_specs_match_identical() -> None:
    spec = _make_spec("handle-a", "{}", WEBHOOK)
    assert _specs_match(spec, spec)


def test_specs_match_copies() -> None:
    spec = _make_spec("handle-a", "{}", WEBHOOK)
    copy = {k: v for k, v in spec.items()}
    assert _specs_match(spec, copy)


def test_specs_mismatch_different_handle() -> None:
    a = _make_spec("handle-a", "{}", WEBHOOK)
    b = _make_spec("handle-b", "{}", WEBHOOK)
    assert not _specs_match(a, b)


def test_specs_mismatch_different_webhook() -> None:
    a = _make_spec("handle", "{}", "https://a.com")
    b = _make_spec("handle", "{}", "https://b.com")
    assert not _specs_match(a, b)


def test_specs_match_ignores_extra_keys() -> None:
    spec = _make_spec("handle", "{}", WEBHOOK)
    augmented = {**spec, "extra_server_field": "ignored", "createdAt": "2024-01-01"}
    assert _specs_match(spec, augmented)


def test_specs_mismatch_different_trigger() -> None:
    a = _make_spec("handle", "{}", WEBHOOK)
    b = _make_spec("handle", "{}", WEBHOOK)
    b["triggers"][0]["caseTrigger"]["rateLimit"]["count"] = 999
    assert not _specs_match(a, b)


def test_format_spec_diff_shows_changes() -> None:
    a = _make_spec("handle", "{}", "https://old.com")
    b = _make_spec("handle", "{}", "https://new.com")
    diff = _format_spec_diff(b, a)
    assert "---" in diff
    assert "+++" in diff
    assert "old.com" in diff
    assert "new.com" in diff


def test_format_spec_diff_empty_when_identical() -> None:
    spec = _make_spec("handle", "{}", WEBHOOK)
    diff = _format_spec_diff(spec, spec)
    assert diff == ""


def test_spec_compare_keys_covers_functional_fields() -> None:
    assert "triggers" in SPEC_COMPARE_KEYS
    assert "steps" in SPEC_COMPARE_KEYS
    assert "handle" in SPEC_COMPARE_KEYS
