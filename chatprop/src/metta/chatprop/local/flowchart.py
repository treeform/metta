"""Shared flowchart rendering and export helpers for chatprop."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from metta.chatprop.local.archive_support import write_json_text

DEFAULT_FLOWCHART_MIN_NODE_COUNT = 1
DEFAULT_FLOWCHART_MIN_EDGE_COUNT = 1
DEFAULT_FLOWCHART_MAX_NODES = 120
DEFAULT_FLOWCHART_MAX_EDGES = 350


class FlowchartNode(BaseModel):
    id: str
    label: str
    kind: Literal["explicit", "implicit"] = "implicit"
    count: int = 0
    argument_samples: list[str] = Field(default_factory=list)


class FlowchartEdge(BaseModel):
    source: str
    target: str
    phase: str = "flow"
    count: int = 0


class FlowchartGraph(BaseModel):
    nodes: list[FlowchartNode] = Field(default_factory=list)
    edges: list[FlowchartEdge] = Field(default_factory=list)
    graph_scope: str | None = None
    revision_prevention_scope: str | None = None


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


def render_mermaid_flowchart(
    graph: dict[str, Any],
    *,
    min_node_count: int = DEFAULT_FLOWCHART_MIN_NODE_COUNT,
    min_edge_count: int = DEFAULT_FLOWCHART_MIN_EDGE_COUNT,
    max_nodes: int = DEFAULT_FLOWCHART_MAX_NODES,
    max_edges: int = DEFAULT_FLOWCHART_MAX_EDGES,
) -> dict[str, Any]:
    parsed = FlowchartGraph.model_validate(graph)
    selected_nodes = [
        node for node in sorted(parsed.nodes, key=lambda item: (-item.count, item.id)) if node.count >= min_node_count
    ][:max_nodes]
    id_set = {node.id for node in selected_nodes}
    selected_edges: list[FlowchartEdge] = []
    for edge in sorted(parsed.edges, key=lambda item: (-item.count, item.phase)):
        if edge.count < min_edge_count:
            continue
        if edge.source not in id_set or edge.target not in id_set:
            continue
        selected_edges.append(edge)
        if len(selected_edges) >= max_edges:
            break

    used_node_ids = {value for edge in selected_edges for value in (edge.source, edge.target)}
    if used_node_ids:
        selected_nodes = [node for node in selected_nodes if node.id in used_node_ids]

    mermaid_nodes: list[dict[str, str]] = []
    for node in selected_nodes:
        label = f"{node.label}<br/>count={node.count}"
        if node.argument_samples:
            label = f"{node.label}<br/>arg={_escape_mermaid(node.argument_samples[0])}<br/>count={node.count}"
        mermaid_nodes.append(
            {
                "id": node.id,
                "label": label,
                "class_name": node.kind,
            }
        )

    mermaid_edges: list[dict[str, str]] = []
    for edge in selected_edges:
        mermaid_edges.append({"source": edge.source, "target": edge.target, "label": f"{edge.count} {edge.phase}"})

    selected_graph = {
        "nodes": [node.model_dump() for node in selected_nodes],
        "edges": [edge.model_dump() for edge in selected_edges],
        "node_count": len(selected_nodes),
        "edge_count": len(selected_edges),
        "graph_scope": parsed.graph_scope,
        "revision_prevention_scope": parsed.revision_prevention_scope,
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
