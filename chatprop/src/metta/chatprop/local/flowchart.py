"""Shared flowchart rendering and export helpers for chatprop."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from metta.chatprop.local.archive_support import write_json_text

DEFAULT_FLOWCHART_MIN_NODE_COUNT = 1
DEFAULT_FLOWCHART_MIN_EDGE_COUNT = 1
DEFAULT_FLOWCHART_MAX_NODES = 120
DEFAULT_FLOWCHART_MAX_EDGES = 350


def _escape_mermaid(value: str) -> str:
    return value.replace('"', "'")


def render_mermaid_graph(
    *,
    direction: str,
    alias_prefix: str,
    class_definitions: list[str],
    nodes: list[dict[str, str]],
    edges: list[dict[str, str]],
) -> str:
    node_alias = {node["id"]: f"{alias_prefix}{index}" for index, node in enumerate(nodes)}
    lines = [f"graph {direction}", *class_definitions]

    for node in nodes:
        alias = node_alias[node["id"]]
        lines.append(f'{alias}["{_escape_mermaid(node["label"])}"]')
        if "class_name" in node:
            lines.append(f"class {alias} {node['class_name']};")

    for edge in edges:
        source = edge["source"]
        target = edge["target"]
        if source not in node_alias or target not in node_alias:
            continue
        label = edge.get("label", "")
        if label:
            lines.append(f'{node_alias[source]} -- "{_escape_mermaid(label)}" --> {node_alias[target]}')
        else:
            lines.append(f"{node_alias[source]} --> {node_alias[target]}")

    return "\n".join(lines) + "\n"


def _compact_label(node: dict[str, Any]) -> str:
    label = node.get("label") if isinstance(node.get("label"), str) else str(node.get("id", "unknown"))
    count = int(node.get("count", 0))
    args = node.get("argument_samples")
    if isinstance(args, list) and args:
        first = args[0]
        if isinstance(first, str) and first:
            return f"{label}<br/>arg={_escape_mermaid(first)}<br/>count={count}"
    return f"{label}<br/>count={count}"


def _select_nodes(graph: dict[str, Any], *, min_node_count: int, max_nodes: int) -> list[dict[str, Any]]:
    nodes_raw = graph.get("nodes")
    if not isinstance(nodes_raw, list):
        return []
    nodes = [node for node in nodes_raw if isinstance(node, dict)]
    nodes.sort(key=lambda node: (-int(node.get("count", 0)), str(node.get("id", ""))))
    filtered = [node for node in nodes if int(node.get("count", 0)) >= min_node_count]
    return filtered[:max_nodes]


def _select_edges(
    graph: dict[str, Any],
    *,
    allowed_node_ids: set[str],
    min_edge_count: int,
    max_edges: int,
) -> list[dict[str, Any]]:
    edges_raw = graph.get("edges")
    if not isinstance(edges_raw, list):
        return []
    edges = [edge for edge in edges_raw if isinstance(edge, dict)]
    edges.sort(key=lambda edge: (-int(edge.get("count", 0)), str(edge.get("phase", ""))))
    selected: list[dict[str, Any]] = []
    for edge in edges:
        count = int(edge.get("count", 0))
        source = edge.get("source")
        target = edge.get("target")
        if count < min_edge_count:
            continue
        if not isinstance(source, str) or not isinstance(target, str):
            continue
        if source not in allowed_node_ids or target not in allowed_node_ids:
            continue
        selected.append(edge)
        if len(selected) >= max_edges:
            break
    return selected


def _node_class(node: dict[str, Any]) -> str:
    kind = node.get("kind")
    if kind == "explicit":
        return "explicit"
    return "implicit"


def render_mermaid_flowchart(
    graph: dict[str, Any],
    *,
    min_node_count: int = DEFAULT_FLOWCHART_MIN_NODE_COUNT,
    min_edge_count: int = DEFAULT_FLOWCHART_MIN_EDGE_COUNT,
    max_nodes: int = DEFAULT_FLOWCHART_MAX_NODES,
    max_edges: int = DEFAULT_FLOWCHART_MAX_EDGES,
) -> dict[str, Any]:
    selected_nodes = _select_nodes(graph, min_node_count=min_node_count, max_nodes=max_nodes)
    node_ids = [node.get("id") for node in selected_nodes if isinstance(node.get("id"), str)]
    id_set = set(node_ids)
    selected_edges = _select_edges(
        graph,
        allowed_node_ids=id_set,
        min_edge_count=min_edge_count,
        max_edges=max_edges,
    )
    used_node_ids = {
        value for edge in selected_edges for value in (edge.get("source"), edge.get("target")) if isinstance(value, str)
    }
    if used_node_ids:
        selected_nodes = [node for node in selected_nodes if node.get("id") in used_node_ids]
        node_ids = [node.get("id") for node in selected_nodes if isinstance(node.get("id"), str)]

    mermaid_nodes: list[dict[str, str]] = []
    for node in selected_nodes:
        node_id = node.get("id")
        if not isinstance(node_id, str):
            continue
        mermaid_nodes.append(
            {
                "id": node_id,
                "label": _compact_label(node),
                "class_name": _node_class(node),
            }
        )

    mermaid_edges: list[dict[str, str]] = []
    for edge in selected_edges:
        source = edge.get("source")
        target = edge.get("target")
        if not isinstance(source, str) or not isinstance(target, str):
            continue
        phase = edge.get("phase") if isinstance(edge.get("phase"), str) else "flow"
        count = int(edge.get("count", 0))
        mermaid_edges.append({"source": source, "target": target, "label": f"{count} {phase}"})

    selected_graph = {
        "nodes": selected_nodes,
        "edges": selected_edges,
        "node_count": len(selected_nodes),
        "edge_count": len(selected_edges),
        "graph_scope": graph.get("graph_scope"),
        "revision_prevention_scope": graph.get("revision_prevention_scope"),
    }
    return {
        "mermaid": render_mermaid_graph(
            direction="LR",
            alias_prefix="n",
            class_definitions=[
                "classDef implicit fill:#123728,stroke:#2ca36b,color:#d5f5e3;",
                "classDef explicit fill:#1f2d42,stroke:#60a5fa,color:#dbeafe;",
            ],
            nodes=mermaid_nodes,
            edges=mermaid_edges,
        ),
        "selected_graph": selected_graph,
    }


def build_flowchart_payload(
    graph: dict[str, Any],
    *,
    min_node_count: int = DEFAULT_FLOWCHART_MIN_NODE_COUNT,
    min_edge_count: int = DEFAULT_FLOWCHART_MIN_EDGE_COUNT,
    max_nodes: int = DEFAULT_FLOWCHART_MAX_NODES,
    max_edges: int = DEFAULT_FLOWCHART_MAX_EDGES,
    catalog: dict[str, Any] | None = None,
    catalog_generated_at: str | None = None,
    session_count: int | None = None,
    branch_count: int | None = None,
    options: dict[str, int] | None = None,
) -> dict[str, Any]:
    resolved_options = options or {
        "min_node_count": min_node_count,
        "min_edge_count": min_edge_count,
        "max_nodes": max_nodes,
        "max_edges": max_edges,
    }
    rendered = render_mermaid_flowchart(graph, **resolved_options)
    payload: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "workflow_graph": graph,
        "selected_graph": rendered["selected_graph"],
        "mermaid": rendered["mermaid"],
    }
    if catalog is not None:
        if catalog_generated_at is None and isinstance(catalog.get("generated_at"), str):
            catalog_generated_at = catalog["generated_at"]
        if session_count is None and isinstance(catalog.get("session_count"), int):
            session_count = catalog["session_count"]
        if branch_count is None and isinstance(catalog.get("branch_count"), int):
            branch_count = catalog["branch_count"]
    payload["options"] = resolved_options
    if catalog_generated_at:
        payload["catalog_generated_at"] = catalog_generated_at
    if session_count is not None:
        payload["session_count"] = session_count
    if branch_count is not None:
        payload["branch_count"] = branch_count
    return payload


def build_flowchart_artifacts(
    *,
    config: Any | None = None,
    refresh: bool = False,
    min_node_count: int = DEFAULT_FLOWCHART_MIN_NODE_COUNT,
    min_edge_count: int = DEFAULT_FLOWCHART_MIN_EDGE_COUNT,
    max_nodes: int = DEFAULT_FLOWCHART_MAX_NODES,
    max_edges: int = DEFAULT_FLOWCHART_MAX_EDGES,
) -> dict[str, Any]:
    from metta.chatprop.local.backend.server import build_catalog_snapshot  # noqa: PLC0415

    catalog = build_catalog_snapshot(config=config, refresh=refresh)
    graph = catalog.get("workflow_graph")
    if not isinstance(graph, dict):
        graph = {}
    return build_flowchart_payload(
        graph,
        min_node_count=min_node_count,
        min_edge_count=min_edge_count,
        max_nodes=max_nodes,
        max_edges=max_edges,
        catalog=catalog,
    )


def write_flowchart_outputs(
    *,
    payload: dict[str, Any],
    mermaid_path: Path,
    json_path: Path | None = None,
) -> None:
    mermaid_path.parent.mkdir(parents=True, exist_ok=True)
    mermaid_path.write_text(str(payload.get("mermaid", "")), encoding="utf-8")
    if json_path is None:
        return
    write_json_text(json_path, payload)
