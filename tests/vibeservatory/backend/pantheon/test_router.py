from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.vibeservatory.backend.helpers import create_test_client
from vibeservatory.backend.dashboard_backend.config import settings
from vibeservatory.backend.dashboard_backend.pantheon.router import create_pantheon_router


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_pantheon_router_returns_seeded_stories_when_no_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "DASHBOARD_PANTHEON_ROOT", str(tmp_path))

    client = create_test_client(create_pantheon_router())

    response = client.get("/pantheon/v1/stories")
    assert response.status_code == 200
    payload = response.json()

    assert payload["title"] == "Pantheon Trajectory Bank"
    assert payload["summary"]["story_count"] == 3
    assert payload["summary"]["hall_counts"] == {"fame": 1, "same": 1, "lame": 1}
    assert payload["source_root"] == str(tmp_path)
    assert len(payload["stories"]) == 3
    assert {story["hall"] for story in payload["stories"]} == {"fame", "same", "lame"}
    assert all(story["source"] == "seeded" for story in payload["stories"])
    assert all(story["trajectory"] for story in payload["stories"])
    assert all(story["beats"] for story in payload["stories"])
    assert all(story["learning_targets"] for story in payload["stories"])


def test_pantheon_router_prefers_filesystem_stories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_json(
        tmp_path / "stories.json",
        {
            "title": "Filesystem Pantheon",
            "description": "Replay-mined trajectory bank from filesystem fixtures.",
            "stories": [
                {
                    "story_id": "fs-fame",
                    "hall": "fame",
                    "title": "Filesystem Fame",
                    "motif": "Extracted motif from replay cluster.",
                    "summary": "A unique success behavior discovered in replay mining.",
                    "policy": "policy-a:v1",
                    "run_id": "run-a",
                    "episode_id": "episode-1",
                    "created_at": "2026-03-03T10:00:00Z",
                    "tags": ["rare", "success"],
                    "trajectory": {
                        "map_name": "frozen_junction",
                        "role": "aligner",
                        "objective": "junction-hold",
                        "outcome": "win",
                        "duration_ticks": 284,
                    },
                    "beats": [
                        {
                            "label": "Stabilize west lane",
                            "summary": "Two defenders alternated without dropping route coverage.",
                            "tick": 34,
                        }
                    ],
                    "evidence": [
                        {
                            "label": "Control window",
                            "detail": "Held three junctions for 141 ticks after the first flip.",
                        }
                    ],
                    "learning_targets": ["closing discipline", "support rotation"],
                },
                {
                    "story_id": "fs-lame",
                    "hall": "lame",
                    "title": "Filesystem Lame",
                    "motif": "Recurring failure loop motif.",
                    "summary": "A repeated bad pattern discovered in replay mining.",
                    "policy": "policy-b:v2",
                    "run_id": "run-b",
                    "episode_id": "episode-2",
                    "created_at": "2026-03-02T10:00:00Z",
                    "tags": ["failure", "loop"],
                    "trajectory": {
                        "map_name": "ore_spine",
                        "role": "miner",
                        "objective": "economy-bootstrap",
                        "outcome": "loss",
                        "duration_ticks": 301,
                    },
                    "beats": [
                        {
                            "label": "Loop without conversion",
                            "summary": "Cargo kept bouncing between home and extractor with no deposit pressure.",
                            "tick": 58,
                        }
                    ],
                    "evidence": [
                        {
                            "label": "Missed timing",
                            "detail": "Enemy scramble lane opened while both resource units stayed local.",
                        }
                    ],
                    "learning_targets": ["pressure windows"],
                },
            ],
        },
    )
    monkeypatch.setattr(settings, "DASHBOARD_PANTHEON_ROOT", str(tmp_path))

    client = create_test_client(create_pantheon_router())

    response = client.get("/pantheon/v1/stories")
    assert response.status_code == 200
    payload = response.json()

    assert payload["title"] == "Filesystem Pantheon"
    assert payload["description"] == "Replay-mined trajectory bank from filesystem fixtures."
    assert payload["summary"] == {
        "story_count": 2,
        "hall_counts": {"fame": 1, "same": 0, "lame": 1},
        "policy_count": 2,
        "replay_linked_count": 0,
        "trajectory_story_count": 2,
        "learning_target_count": 3,
    }
    assert payload["source_root"] == str(tmp_path)
    assert [story["story_id"] for story in payload["stories"]] == ["fs-fame", "fs-lame"]
    assert all(story["source"] == "filesystem" for story in payload["stories"])
    assert payload["stories"][0]["trajectory"]["map_name"] == "frozen_junction"
    assert payload["stories"][0]["beats"][0]["label"] == "Stabilize west lane"
    assert payload["stories"][0]["evidence"][0]["label"] == "Control window"


def test_pantheon_router_keeps_root_metadata_and_normalizes_summary_counts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stories_dir = tmp_path / "stories"
    stories_dir.mkdir(parents=True)
    _write_json(
        tmp_path / "stories.json",
        {
            "title": "Canonical Pantheon",
            "description": "Metadata-only root bundle.",
        },
    )
    _write_json(
        stories_dir / "stories.json",
        {
            "title": "Overridden by nested bundle",
            "description": "This should not replace root metadata.",
            "stories": [
                {
                    "story_id": "fs-fame",
                    "hall": "fame",
                    "title": "Filesystem Fame",
                    "motif": "Extracted motif from replay cluster.",
                    "summary": "A unique success behavior discovered in replay mining.",
                    "policy": "policy-a",
                    "created_at": "2026-03-03T10:00:00Z",
                    "learning_targets": ["closing discipline", " closing discipline "],
                    "replay_url": "",
                },
                {
                    "story_id": "fs-same",
                    "hall": "same",
                    "title": "Filesystem Same",
                    "motif": "Repeated stable pattern.",
                    "summary": "A recurring baseline pattern discovered in replay mining.",
                    "policy": " policy-a ",
                    "created_at": "2026-03-02T10:00:00Z",
                    "learning_targets": ["closing discipline"],
                    "replay_url": "https://example.com/replay",
                },
            ],
        },
    )
    monkeypatch.setattr(settings, "DASHBOARD_PANTHEON_ROOT", str(tmp_path))

    client = create_test_client(create_pantheon_router())

    response = client.get("/pantheon/v1/stories")
    assert response.status_code == 200
    payload = response.json()

    assert payload["title"] == "Canonical Pantheon"
    assert payload["description"] == "Metadata-only root bundle."
    assert payload["summary"]["policy_count"] == 1
    assert payload["summary"]["replay_linked_count"] == 1
    assert payload["summary"]["learning_target_count"] == 1
    assert [story["story_id"] for story in payload["stories"]] == ["fs-fame", "fs-same"]


def test_pantheon_router_skips_invalid_files_and_stories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stories_dir = tmp_path / "stories"
    stories_dir.mkdir(parents=True)
    _write_json(
        stories_dir / "good.json",
        [
            {
                "story_id": "fs-good",
                "hall": "fame",
                "title": "Filesystem Good",
                "motif": "A valid extracted motif.",
                "summary": "A valid filesystem story should still be returned.",
                "policy": "policy-good:v1",
                "run_id": "run-good",
                "episode_id": "episode-good",
                "created_at": "2026-03-04T10:00:00Z",
                "tags": ["valid"],
            },
            {
                "story_id": "fs-invalid-hall",
                "hall": "legend",
                "title": "Invalid Hall",
                "motif": "This should be skipped.",
                "summary": "Invalid hall should not fail the full endpoint.",
                "policy": "policy-invalid:v1",
                "created_at": "2026-03-04T09:00:00Z",
            },
            {
                "story_id": "fs-invalid-created-at",
                "hall": "same",
                "title": "Invalid Created At",
                "motif": "This should be skipped.",
                "summary": "Malformed timestamps should not fail the full endpoint.",
                "policy": "policy-invalid:v2",
                "created_at": "not-a-timestamp",
            },
        ],
    )
    (stories_dir / "bad.json").write_text("{ definitely-not-json", encoding="utf-8")
    monkeypatch.setattr(settings, "DASHBOARD_PANTHEON_ROOT", str(tmp_path))

    client = create_test_client(create_pantheon_router())

    response = client.get("/pantheon/v1/stories")
    assert response.status_code == 200
    payload = response.json()

    assert payload["source_root"] == str(tmp_path)
    assert [story["story_id"] for story in payload["stories"]] == ["fs-good"]
    assert payload["stories"][0]["source"] == "filesystem"


def test_pantheon_router_requires_softmax_auth_when_dev_bypass_disabled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "DASHBOARD_PANTHEON_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "DASHBOARD_DEV_AUTH_BYPASS", False)

    client = create_test_client(create_pantheon_router(), base_url="http://dashboard.example.com")

    response = client.get("/pantheon/v1/stories")
    assert response.status_code == 401
    assert response.json()["detail"] == "Failed to authenticate"
