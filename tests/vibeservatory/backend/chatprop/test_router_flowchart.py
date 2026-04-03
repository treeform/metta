from __future__ import annotations

from pathlib import Path

import pytest

from metta.chatprop.config import ChatpropConfig, DaemonConfig, SourceConfig
from tests.vibeservatory.backend.helpers import create_test_client
from vibeservatory.backend.dashboard_backend.chatprop.router import create_chatprop_router


def _test_config(state_dir: Path) -> ChatpropConfig:
    return ChatpropConfig(
        claude_code=SourceConfig(path=state_dir / "claude"),
        codex=SourceConfig(path=state_dir / "codex"),
        daemon=DaemonConfig(poll_interval_seconds=30, inactivity_threshold_seconds=60),
        state_dir=state_dir,
    )


def _flowchart_payload() -> dict[str, object]:
    return {
        "workflow_graph": {
            "nodes": [
                {"id": "goal", "label": "Goal", "count": 6},
                {"id": "tool", "label": "Tool", "count": 4},
            ],
            "edges": [
                {"source": "goal", "target": "tool", "count": 3, "phase": "dispatch"},
            ],
        },
        "min_node_count": 1,
        "min_edge_count": 1,
        "max_nodes": 10,
        "max_edges": 10,
    }


def test_chatprop_flowchart_render_returns_payload_for_inline_graph() -> None:
    client = create_test_client(create_chatprop_router())

    response = client.post("/chatprop/api/flowchart/render", json=_flowchart_payload())

    assert response.status_code == 200
    payload = response.json()
    assert payload["selected_graph"]["node_count"] == 2
    assert payload["selected_graph"]["edge_count"] == 1
    assert "graph LR" in payload["mermaid"]


def test_chatprop_flowchart_save_uses_current_export_defaults(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        "vibeservatory.backend.dashboard_backend.chatprop.router.load_config",
        lambda: _test_config(tmp_path),
    )

    client = create_test_client(create_chatprop_router())

    response = client.post("/chatprop/api/flowchart/save", json=_flowchart_payload())

    assert response.status_code == 200
    payload = response.json()
    expected_mermaid = tmp_path / "cache" / "exports" / "chatprop_flowchart.mmd"
    expected_json = tmp_path / "cache" / "exports" / "chatprop_flowchart.json"
    assert payload["saved"] is True
    assert payload["mermaid_path"] == str(expected_mermaid)
    assert payload["json_path"] == str(expected_json)
    assert expected_mermaid.read_text(encoding="utf-8").startswith("graph LR")
