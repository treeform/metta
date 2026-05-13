"use client";

import clsx from "clsx";
import { CSSProperties, useEffect, useMemo, useState } from "react";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { V2SchemaResponse, V2SchemaTable } from "@observatory/lib/api";

const CATEGORY_ORDER = [
  {
    key: "identity",
    title: "Identity and ownership",
    tables: ["players", "games", "policy_versions"],
  },
  {
    key: "configuration",
    title: "Coworld configuration",
    tables: ["mods", "mod_env_configs", "mettagrid_env_configs"],
  },
  {
    key: "competition",
    title: "Competition structure",
    tables: [
      "leagues",
      "divisions",
      "league_submissions",
      "league_policy_memberships",
    ],
  },
  {
    key: "execution",
    title: "Rounds, pools, and episodes",
    tables: [
      "rounds",
      "round_results",
      "policy_pools",
      "policy_pool_entries",
      "episode_requests",
      "episode_request_policies",
      "job_requests",
      "episode_jobs",
      "episodes",
    ],
  },
];

const CATEGORY_STYLES = [
  {
    clusterFill: "rgba(108, 92, 231, 0.08)",
    nodeFill: "rgba(108, 92, 231, 0.18)",
    nodeStroke: "#8f85ff",
  },
  {
    clusterFill: "rgba(116, 185, 255, 0.08)",
    nodeFill: "rgba(116, 185, 255, 0.18)",
    nodeStroke: "#67adff",
  },
  {
    clusterFill: "rgba(253, 203, 110, 0.08)",
    nodeFill: "rgba(253, 203, 110, 0.16)",
    nodeStroke: "#d9ad54",
  },
  {
    clusterFill: "rgba(0, 206, 201, 0.08)",
    nodeFill: "rgba(0, 206, 201, 0.16)",
    nodeStroke: "#00cec9",
  },
];

const GRAPH_BACKGROUND_STYLE = {
  background:
    "radial-gradient(circle at top, rgba(162, 155, 254, 0.08), transparent 34%), linear-gradient(rgba(255,255,255,0.02) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.02) 1px, transparent 1px), var(--bg)",
  backgroundSize: "auto, 24px 24px, 24px 24px, auto",
} as CSSProperties;

type GraphNode = {
  table: V2SchemaTable;
  categoryIndex: number;
  width: number;
  height: number;
  x: number;
  y: number;
};

type GraphEdge = {
  child: string;
  parent: string;
  optional: boolean;
};

type ViewMode = "lanes" | "free";

function titleize(name: string): string {
  return name
    .split("_")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : part))
    .join(" ");
}

function splitTitle(name: string): string[] {
  const words = titleize(name).split(" ");
  if (words.length <= 2) return [words.join(" ")];
  const midpoint = Math.ceil(words.length / 2);
  return [words.slice(0, midpoint).join(" "), words.slice(midpoint).join(" ")];
}

function isJunctionTable(table: V2SchemaTable): boolean {
  const foreignKeys = new Set(
    table.foreign_keys.map((foreignKey) => foreignKey.from),
  );
  if (foreignKeys.size < 2) return false;
  const significantColumns = table.columns
    .map((column) => column.name)
    .filter(
      (columnName) => !["id", "created_at", "notes"].includes(columnName),
    );
  return significantColumns.every(
    (columnName) =>
      foreignKeys.has(columnName) ||
      columnName === "canonical" ||
      columnName.startsWith("is_"),
  );
}

function buildGraph(schema: V2SchemaResponse | null) {
  const tables = schema?.tables ?? [];
  if (tables.length === 0) return null;

  const tableByName = Object.fromEntries(
    tables.map((table) => [table.name, table]),
  );
  const lanes = CATEGORY_ORDER.map((category) =>
    category.tables.filter((tableName) => tableByName[tableName]),
  );
  const uncategorized = tables
    .map((table) => table.name)
    .filter(
      (tableName) =>
        !CATEGORY_ORDER.some((category) => category.tables.includes(tableName)),
    )
    .sort();
  if (uncategorized.length > 0) {
    lanes.push(uncategorized);
  }

  const nodeWidth = 184;
  const nodeHeight = 72;
  const junctionWidth = 156;
  const junctionHeight = 56;
  const laneWidth = 240;
  const laneGap = 40;
  const topPadding = 76;
  const leftPadding = 32;
  const rowGap = 22;

  const nodes: GraphNode[] = [];
  lanes.forEach((lane, laneIndex) => {
    lane.forEach((tableName, index) => {
      const table = tableByName[tableName];
      const compact = isJunctionTable(table);
      const width = compact ? junctionWidth : nodeWidth;
      const height = compact ? junctionHeight : nodeHeight;
      nodes.push({
        table,
        categoryIndex: laneIndex,
        width,
        height,
        x:
          leftPadding +
          laneIndex * (laneWidth + laneGap) +
          (laneWidth - width) / 2,
        y: topPadding + index * (nodeHeight + rowGap),
      });
    });
  });

  const nodeByName = Object.fromEntries(
    nodes.map((node) => [node.table.name, node]),
  );
  const edges: GraphEdge[] = tables.flatMap((table) =>
    table.foreign_keys
      .filter((foreignKey) => nodeByName[foreignKey.table])
      .map((foreignKey) => ({
        child: table.name,
        parent: foreignKey.table,
        optional: foreignKey.optional,
      })),
  );

  const width =
    leftPadding * 2 +
    lanes.length * laneWidth +
    Math.max(0, lanes.length - 1) * laneGap;
  const height =
    topPadding + Math.max(0, ...nodes.map((node) => node.y + node.height)) + 48;

  return { nodes, nodeByName, edges, width, height, lanes };
}

function buildFreeGraph(schema: V2SchemaResponse | null) {
  const tables = schema?.tables ?? [];
  if (tables.length === 0) return null;

  const tableByName = Object.fromEntries(
    tables.map((table) => [table.name, table]),
  );
  const categoryIndexOf = (tableName: string): number => {
    for (let index = 0; index < CATEGORY_ORDER.length; index++) {
      if (CATEGORY_ORDER[index].tables.includes(tableName)) return index;
    }
    return CATEGORY_ORDER.length;
  };

  const parentsByTable: Record<string, string[]> = {};
  const childrenByTable: Record<string, string[]> = {};
  for (const table of tables) {
    parentsByTable[table.name] = [];
    childrenByTable[table.name] = [];
  }
  for (const table of tables) {
    const seen = new Set<string>();
    for (const foreignKey of table.foreign_keys) {
      if (foreignKey.table === table.name) continue;
      if (!tableByName[foreignKey.table]) continue;
      if (seen.has(foreignKey.table)) continue;
      seen.add(foreignKey.table);
      parentsByTable[table.name].push(foreignKey.table);
      childrenByTable[foreignKey.table].push(table.name);
    }
  }

  const level: Record<string, number> = {};
  const remaining = new Set(tables.map((table) => table.name));
  let currentLevel = 0;
  while (remaining.size > 0) {
    const ready = [...remaining].filter((tableName) =>
      parentsByTable[tableName].every((parent) => !remaining.has(parent)),
    );
    if (ready.length === 0) {
      for (const tableName of remaining) level[tableName] = currentLevel;
      break;
    }
    for (const tableName of ready) {
      level[tableName] = currentLevel;
      remaining.delete(tableName);
    }
    currentLevel += 1;
  }

  const maxLevel = Math.max(0, ...Object.values(level));
  const byLevel: string[][] = Array.from({ length: maxLevel + 1 }, () => []);
  for (const table of tables) byLevel[level[table.name]].push(table.name);
  for (const row of byLevel) {
    row.sort((a, b) => {
      const catA = categoryIndexOf(a);
      const catB = categoryIndexOf(b);
      if (catA !== catB) return catA - catB;
      return a.localeCompare(b);
    });
  }

  const nodeWidth = 168;
  const nodeHeight = 60;
  const horizontalSpacing = 28;
  const verticalSpacing = 120;
  const topPadding = 56;
  const leftPadding = 72;
  const rightPadding = 32;

  const maxCount = Math.max(...byLevel.map((row) => row.length));
  const canvasWidth =
    leftPadding +
    rightPadding +
    maxCount * nodeWidth +
    Math.max(0, maxCount - 1) * horizontalSpacing;

  const positionOf: Record<string, { x: number; y: number }> = {};
  const recompute = () => {
    byLevel.forEach((row, lvl) => {
      const rowWidth =
        row.length * nodeWidth +
        Math.max(0, row.length - 1) * horizontalSpacing;
      const startX =
        leftPadding + (canvasWidth - leftPadding - rightPadding - rowWidth) / 2;
      row.forEach((name, index) => {
        positionOf[name] = {
          x: startX + index * (nodeWidth + horizontalSpacing),
          y: topPadding + lvl * verticalSpacing,
        };
      });
    });
  };
  recompute();

  const barycenter = (
    names: string[],
    neighborsOf: (name: string) => string[],
    fallback: number,
  ) => {
    return names
      .map((name) => {
        const near = neighborsOf(name);
        const avg =
          near.length === 0
            ? fallback
            : near.reduce((sum, key) => sum + (positionOf[key]?.x ?? 0), 0) /
              near.length;
        return { name, avg };
      })
      .sort((a, b) => a.avg - b.avg)
      .map((entry) => entry.name);
  };

  for (let pass = 0; pass < 6; pass++) {
    for (let lvl = 1; lvl <= maxLevel; lvl++) {
      byLevel[lvl] = barycenter(
        byLevel[lvl],
        (name) => parentsByTable[name],
        positionOf[byLevel[lvl][0]]?.x ?? 0,
      );
    }
    recompute();
    for (let lvl = maxLevel - 1; lvl >= 0; lvl--) {
      byLevel[lvl] = barycenter(
        byLevel[lvl],
        (name) => childrenByTable[name],
        positionOf[byLevel[lvl][0]]?.x ?? 0,
      );
    }
    recompute();
  }

  const nodes: GraphNode[] = tables.map((table) => ({
    table,
    categoryIndex: categoryIndexOf(table.name),
    width: nodeWidth,
    height: nodeHeight,
    x: positionOf[table.name].x,
    y: positionOf[table.name].y,
  }));

  const nodeByName = Object.fromEntries(
    nodes.map((node) => [node.table.name, node]),
  );
  const edges: GraphEdge[] = tables.flatMap((table) =>
    table.foreign_keys
      .filter(
        (foreignKey) =>
          nodeByName[foreignKey.table] && foreignKey.table !== table.name,
      )
      .map((foreignKey) => ({
        child: table.name,
        parent: foreignKey.table,
        optional: foreignKey.optional,
      })),
  );

  const canvasHeight =
    topPadding * 2 + maxLevel * verticalSpacing + nodeHeight + 24;

  return {
    nodes,
    nodeByName,
    edges,
    width: canvasWidth,
    height: canvasHeight,
    levels: byLevel,
    leftPadding,
    topPadding,
    verticalSpacing,
    nodeHeight,
  };
}

function edgePath(from: GraphNode, to: GraphNode): string {
  const startX = from.x + from.width / 2;
  const startY = from.y + from.height / 2;
  const endX = to.x + to.width / 2;
  const endY = to.y + to.height / 2;
  const midX = startX + (endX - startX) / 2;
  return `M ${startX} ${startY} C ${midX} ${startY}, ${midX} ${endY}, ${endX} ${endY}`;
}

export function RelationshipMap({
  schema,
}: {
  schema: V2SchemaResponse | null;
}) {
  const [selectedTableName, setSelectedTableName] = useState<string | null>(
    null,
  );
  const [viewMode, setViewMode] = useState<ViewMode>("lanes");
  const graph = useMemo(() => buildGraph(schema), [schema]);
  const free = useMemo(() => buildFreeGraph(schema), [schema]);
  const activeGraph = viewMode === "lanes" ? graph : free;

  useEffect(() => {
    if (!activeGraph) {
      setSelectedTableName(null);
      return;
    }
    if (!selectedTableName || !activeGraph.nodeByName[selectedTableName]) {
      setSelectedTableName(activeGraph.nodes[0]?.table.name ?? null);
    }
  }, [activeGraph, selectedTableName]);

  const selectedTable = selectedTableName
    ? (schema?.tables.find((table) => table.name === selectedTableName) ?? null)
    : null;
  const selectedForeignKeys = new Set(
    (selectedTable?.foreign_keys ?? []).map((foreignKey) => foreignKey.from),
  );
  const connectedNames = new Set<string>();
  if (selectedTable) {
    connectedNames.add(selectedTable.name);
    schema?.tables.forEach((table) => {
      table.foreign_keys.forEach((foreignKey) => {
        if (
          table.name === selectedTable.name ||
          foreignKey.table === selectedTable.name
        ) {
          connectedNames.add(table.name);
          connectedNames.add(foreignKey.table);
        }
      });
    });
  }

  return (
    <div className="space-y-5">
      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2 text-[12px] leading-5 text-[var(--text-muted)]">
            {viewMode === "lanes" ? (
              <>
                <span className="font-semibold text-[var(--foreground)]">
                  Reading the graph:
                </span>{" "}
                tables are grouped into category lanes; solid arrows are
                required foreign keys and dashed arrows are nullable.
              </>
            ) : (
              <>
                <span className="font-semibold text-[var(--foreground)]">
                  Reading the graph:
                </span>{" "}
                tables are placed by dependency depth (no category columns).
                Roots sit on top; each row below depends on rows above via
                foreign keys. Solid arrows are required, dashed are nullable.
              </>
            )}
          </div>
          <div className="inline-flex rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-1 text-[12px]">
            {(["lanes", "free"] as ViewMode[]).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setViewMode(mode)}
                className={clsx(
                  "rounded-md px-3 py-1 font-semibold transition",
                  viewMode === mode
                    ? "bg-[var(--surface)] text-[var(--foreground)] shadow"
                    : "text-[var(--text-muted)] hover:text-[var(--foreground)]",
                )}
              >
                {mode === "lanes" ? "Category lanes" : "Free graph"}
              </button>
            ))}
          </div>
        </div>
      </div>

      {activeGraph ? (
        <div className="overflow-x-auto rounded-[10px] border border-[var(--border)] bg-[var(--surface)] p-4">
          <svg
            viewBox={`0 0 ${activeGraph.width} ${activeGraph.height}`}
            className="block max-w-[960px] rounded-lg"
            style={GRAPH_BACKGROUND_STYLE}
            role="img"
            aria-label="Relationship graph for Observatory v2 tables"
          >
            <defs>
              <marker
                id="relationship-arrow"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--text-muted)" />
              </marker>
            </defs>
            {viewMode === "lanes" && graph
              ? graph.lanes.map((_, index) => {
                  const style = CATEGORY_STYLES[index % CATEGORY_STYLES.length];
                  const laneX = 20 + index * (240 + 40);
                  return (
                    <g key={`lane-${index}`}>
                      <rect
                        x={laneX}
                        y={20}
                        width={264}
                        height={graph.height - 36}
                        rx={20}
                        fill={style.clusterFill}
                        stroke="rgba(255,255,255,0.08)"
                        strokeWidth={1}
                      />
                      <text
                        x={laneX + 18}
                        y={46}
                        fill="var(--text-muted)"
                        className="text-[12px] font-bold tracking-[0.18em] uppercase"
                      >
                        {(
                          CATEGORY_ORDER[index]?.title ?? "Other"
                        ).toUpperCase()}
                      </text>
                    </g>
                  );
                })
              : null}
            {viewMode === "free" && free
              ? free.levels.map((row, index) => {
                  if (row.length === 0) return null;
                  const rowCenterY =
                    free.topPadding +
                    index * free.verticalSpacing +
                    free.nodeHeight / 2;
                  return (
                    <g key={`level-${index}`}>
                      <line
                        x1={free.leftPadding - 24}
                        y1={rowCenterY}
                        x2={free.width - 16}
                        y2={rowCenterY}
                        stroke="rgba(255,255,255,0.05)"
                        strokeDasharray="2 6"
                      />
                      <text
                        x={20}
                        y={rowCenterY + 4}
                        fill="var(--text-muted)"
                        className="text-[11px] font-bold tracking-[0.16em] uppercase"
                      >
                        {`L${index}`}
                      </text>
                    </g>
                  );
                })
              : null}
            {activeGraph.edges.map((edge) => {
              const child = activeGraph.nodeByName[edge.child];
              const parent = activeGraph.nodeByName[edge.parent];
              const active =
                !!selectedTable &&
                (edge.child === selectedTable.name ||
                  edge.parent === selectedTable.name);
              const dimmed = !!selectedTable && !active;
              return (
                <path
                  key={`${edge.child}-${edge.parent}-${edge.optional ? "optional" : "required"}`}
                  d={edgePath(child, parent)}
                  fill="none"
                  stroke={
                    active
                      ? "rgba(162, 155, 254, 0.72)"
                      : "rgba(255,255,255,0.16)"
                  }
                  strokeWidth={active ? 2.5 : 2}
                  strokeDasharray={edge.optional ? "7 7" : undefined}
                  markerEnd="url(#relationship-arrow)"
                  className={clsx(dimmed && "opacity-30")}
                />
              );
            })}
            {activeGraph.nodes.map((node) => {
              const active = node.table.name === selectedTableName;
              const related =
                !!selectedTable &&
                !active &&
                connectedNames.has(node.table.name);
              const dimmed =
                !!selectedTable && !connectedNames.has(node.table.name);
              const style =
                CATEGORY_STYLES[node.categoryIndex % CATEGORY_STYLES.length];
              const titleLines = splitTitle(node.table.name);
              return (
                <g
                  key={node.table.name}
                  transform={`translate(${node.x}, ${node.y})`}
                  className={clsx("cursor-pointer", dimmed && "opacity-40")}
                  onClick={() => setSelectedTableName(node.table.name)}
                >
                  <rect
                    width={node.width}
                    height={node.height}
                    rx={16}
                    fill={style.nodeFill}
                    stroke={active ? "var(--accent-strong)" : style.nodeStroke}
                    strokeWidth={active ? 2.6 : related ? 2 : 1.5}
                  />
                  <rect
                    x={node.width - 42}
                    y={10}
                    width={30}
                    height={18}
                    rx={9}
                    fill="rgba(15,17,23,0.82)"
                    stroke="rgba(255,255,255,0.14)"
                    strokeWidth={1}
                  />
                  <text
                    x={node.width - 27}
                    y={23}
                    textAnchor="middle"
                    fill="var(--text-muted)"
                    className="text-[11px] font-semibold"
                  >
                    {node.table.row_count ?? "?"}
                  </text>
                  {titleLines.map((line, index) => (
                    <text
                      key={`${node.table.name}-${line}`}
                      x={node.width / 2}
                      y={
                        titleLines.length === 1
                          ? node.height / 2 + 5
                          : 30 + index * 14
                      }
                      textAnchor="middle"
                      fill={
                        active ? "var(--accent-strong)" : "var(--foreground)"
                      }
                      className="text-[13px] font-semibold"
                    >
                      {line}
                    </text>
                  ))}
                </g>
              );
            })}
          </svg>
        </div>
      ) : (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-sm text-[var(--text-muted)]">
          Schema data is not loaded yet.
        </div>
      )}

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5">
        {selectedTable ? (
          <div className="space-y-4">
            <div>
              <div className="text-lg font-semibold text-[var(--foreground)]">
                {titleize(selectedTable.name)}
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 text-[13px] text-[var(--text-muted)]">
                <div>Rows: {selectedTable.row_count ?? "?"}</div>
                <div>Foreign keys: {selectedTable.foreign_keys.length}</div>
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-[13px] font-semibold tracking-[1px] text-[var(--fg-muted)] uppercase">
                Columns
              </h3>
              <div className="max-h-[26rem] overflow-y-auto">
                <Table theme="inner">
                  <TableHeader>
                    <TH>Name</TH>
                    <TH>Type</TH>
                    <TH>Flags</TH>
                    <TH>Ref</TH>
                  </TableHeader>
                  <TableBody>
                    {selectedTable.columns.map((column) => {
                      const foreignKey = selectedTable.foreign_keys.find(
                        (candidate) => candidate.from === column.name,
                      );
                      return (
                        <TR key={`${selectedTable.name}-${column.name}`}>
                          <TD className="font-mono">{column.name}</TD>
                          <TD className="font-mono text-[11px]">
                            {column.type}
                          </TD>
                          <TD>
                            <div className="flex flex-wrap gap-1">
                              {column.pk ? (
                                <span className="rounded-full bg-[rgba(14,39,88,0.1)] px-2 py-0.5 text-[10px] font-semibold tracking-[0.08em] text-[var(--accent-strong)] uppercase">
                                  pk
                                </span>
                              ) : null}
                              <span
                                className={clsx(
                                  "rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-[0.08em] uppercase",
                                  column.nullable
                                    ? "bg-[rgba(143,91,63,0.12)] text-[var(--exclusive)]"
                                    : "bg-[rgba(110,128,80,0.14)] text-[var(--streak)]",
                                )}
                              >
                                {column.nullable ? "nullable" : "required"}
                              </span>
                              {selectedForeignKeys.has(column.name) ? (
                                <span className="rounded-full bg-[rgba(133,158,190,0.18)] px-2 py-0.5 text-[10px] font-semibold tracking-[0.08em] text-[var(--accent-strong)] uppercase">
                                  fk
                                </span>
                              ) : null}
                            </div>
                          </TD>
                          <TD className="font-mono text-[11px]">
                            {foreignKey
                              ? `${foreignKey.table}.${foreignKey.to}`
                              : "—"}
                          </TD>
                        </TR>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>
            </div>
          </div>
        ) : (
          <div className="text-sm text-[var(--text-muted)]">
            Select a table to inspect its row count, columns, and foreign keys.
          </div>
        )}
      </div>
    </div>
  );
}
