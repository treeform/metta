from __future__ import annotations

import importlib.util
import sys
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest


@pytest.fixture()
def exporter(monkeypatch: pytest.MonkeyPatch):
    module_path = Path(__file__).resolve().parents[1] / "scripts" / "export-feed-to-gdoc.py"
    scripts_dir = str(module_path.parent)
    added = False
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
        added = True

    fake_boto3 = types.ModuleType("boto3")
    fake_boto3.client = lambda *_args, **_kwargs: None
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)

    google_module = types.ModuleType("google")
    oauth2_module = types.ModuleType("google.oauth2")
    service_account_module = types.ModuleType("google.oauth2.service_account")

    class _FakeCredentials:
        @staticmethod
        def from_service_account_info(_info, *, scopes):
            return {"scopes": scopes}

    service_account_module.Credentials = _FakeCredentials
    oauth2_module.service_account = service_account_module
    google_module.oauth2 = oauth2_module

    googleapiclient_module = types.ModuleType("googleapiclient")
    discovery_module = types.ModuleType("googleapiclient.discovery")
    discovery_module.build = lambda *_args, **_kwargs: object()
    googleapiclient_module.discovery = discovery_module

    monkeypatch.setitem(sys.modules, "google", google_module)
    monkeypatch.setitem(sys.modules, "google.oauth2", oauth2_module)
    monkeypatch.setitem(sys.modules, "google.oauth2.service_account", service_account_module)
    monkeypatch.setitem(sys.modules, "googleapiclient", googleapiclient_module)
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", discovery_module)

    spec = importlib.util.spec_from_file_location("trainboard_export_feed_to_gdoc", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module

    if added:
        sys.path.remove(scripts_dir)


def test_parse_timestamp_handles_z_suffix_as_utc(exporter) -> None:
    parsed = exporter._parse_timestamp("2026-03-25T17:51:45Z")

    assert parsed is not None
    assert parsed.utcoffset() == timedelta(0)


def test_filter_posts_since_accepts_z_timestamps(exporter) -> None:
    posts = [{"timestamp": "2026-03-25T17:51:45Z", "kind": "analysis"}]
    since_dt = datetime(2026, 3, 25, tzinfo=UTC)

    filtered = exporter._filter_posts(posts, kind=None, since=since_dt)

    assert filtered == posts


def test_filter_and_limit_posts_applies_limit_after_filters(exporter) -> None:
    posts = [
        {"timestamp": "2026-03-26T12:00:00Z", "kind": "status"},
        {"timestamp": "2026-03-26T11:00:00Z", "kind": "status"},
        {"timestamp": "2026-03-26T10:00:00Z", "kind": "status"},
        {"timestamp": "2026-03-26T09:00:00Z", "kind": "analysis_report"},
        {"timestamp": "2026-03-26T08:00:00Z", "kind": "analysis_note"},
        {"timestamp": "2026-03-26T07:00:00Z", "kind": "analysis_extra"},
    ]

    filtered = exporter._filter_and_limit_posts(posts, kind="analysis", since=None, max_posts=2)

    assert [post["kind"] for post in filtered] == ["analysis_report", "analysis_note"]
