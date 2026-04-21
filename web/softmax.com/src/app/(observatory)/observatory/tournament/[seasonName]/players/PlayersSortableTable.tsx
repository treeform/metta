"use client";

import clsx from "clsx";
import { useRouter } from "next/navigation";
import { use, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { StyledLink } from "@observatory/components/StyledLink";
import { formatVoR } from "@observatory/utils/formatVoR";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { matchesRoute, policyVersionRoute } from "@observatory/lib/routes";

import { PercentileBar } from "../PercentileBar";
import { getPolicyColor } from "./policyColor";
import { compareMissingLast, type ScoreSortDirection } from "./scoreSort";
import { useFocusedPolicies } from "./useFocusedPolicies";

function RetirePolicyButton({
  seasonName,
  policyId,
  policyLabel,
}: {
  seasonName: string;
  policyId: string;
  policyLabel: string;
}) {
  const { repo } = use(AppContext);
  const router = useRouter();
  const [retiring, setRetiring] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleRetire = async () => {
    if (!window.confirm(`Retire "${policyLabel}" from this season?`)) return;
    setRetiring(true);
    setError(null);
    try {
      const result = await repo.retirePolicyFromSeason(seasonName, policyId);
      if (result.pools_retired.length > 0) {
        router.refresh();
      } else {
        setError("No active memberships found");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to retire policy");
    } finally {
      setRetiring(false);
    }
  };

  return (
    <div className="inline-flex flex-col items-center gap-0.5">
      <button
        type="button"
        onClick={handleRetire}
        disabled={retiring}
        className="border-ink-terracotta/40 text-ink-terracotta hover:bg-ink-terracotta/5 cursor-pointer rounded border bg-transparent px-2 py-0.5 text-xs transition-colors disabled:cursor-default disabled:opacity-50"
      >
        {retiring ? "..." : "Retire"}
      </button>
      {error && (
        <span className="text-ink-terracotta text-[10px]">{error}</span>
      )}
    </div>
  );
}

type SortDirection = ScoreSortDirection;
const stageSortPrefix = "stage:";

type SortKey = "player" | "entered" | `${typeof stageSortPrefix}${string}`;
type SortState = { key: SortKey; direction: SortDirection } | null;

export type PlayersTableStageColumn = {
  key: string;
  label: string;
  selected: boolean;
};

export type PlayersTableStageCell = {
  hasPool: boolean;
  mean: number | null;
  stddev: number | null;
  percentiles: Record<number, number> | null;
  completed: number;
  failed: number;
  pending: number;
};

export type PlayersTableRow = {
  policyId: string;
  policyLabel: string;
  enteredAt: string;
  enteredAtLabel: string;
  stages: Record<string, PlayersTableStageCell>;
  defaultRank: number;
};

type PlayersSortableTableProps = {
  highlightedPolicyIds?: string[];
  initialFocusedPolicyIds?: string[];
  firstHighlightedRowId?: string;
  seasonName: string;
  hasTournamentProgress: boolean;
  showEnteredColumn: boolean;
  columns: PlayersTableStageColumn[];
  rows: PlayersTableRow[];
};

function defaultSortDirection(sortKey: SortKey): SortDirection {
  return sortKey === "player" ? "asc" : "desc";
}

export function PlayersSortableTable({
  highlightedPolicyIds = [],
  initialFocusedPolicyIds = [],
  firstHighlightedRowId,
  seasonName,
  hasTournamentProgress,
  showEnteredColumn,
  columns,
  rows,
}: PlayersSortableTableProps) {
  const { isSoftmaxAdmin } = use(AppContext);
  const [sortState, setSortState] = useState<SortState>(null);
  const allPolicyIds = useMemo(() => rows.map((row) => row.policyId), [rows]);
  const highlightedPolicyIdSet = useMemo(
    () => new Set(highlightedPolicyIds),
    [highlightedPolicyIds],
  );
  const {
    focusedPolicyIds,
    focusedPolicyIdSet,
    hasFocusedPolicies,
    setFocusedPolicyIds,
    toggleFocusedPolicy,
  } = useFocusedPolicies({
    initialFocusedPolicyIds,
    validPolicyIds: allPolicyIds,
    orderedPolicyIds: allPolicyIds,
  });
  const hasAllPoliciesFocused =
    rows.length > 0 && focusedPolicyIds.length === rows.length;

  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());

  const totalColumns =
    3 + (showEnteredColumn ? 1 : 0) + columns.length + (isSoftmaxAdmin ? 1 : 0);

  // Compute per-stage ranks from scores (descending)
  const stageRanks = useMemo(() => {
    const ranks: Record<
      string,
      Map<string, { rank: number; total: number }>
    > = {};
    for (const col of columns) {
      const scored = rows
        .filter(
          (r) => r.stages[col.key]?.hasPool && r.stages[col.key]?.mean !== null,
        )
        .sort(
          (a, b) =>
            (b.stages[col.key]!.mean ?? 0) - (a.stages[col.key]!.mean ?? 0),
        );
      const map = new Map<string, { rank: number; total: number }>();
      for (let i = 0; i < scored.length; i++) {
        map.set(scored[i].policyId, { rank: i + 1, total: scored.length });
      }
      ranks[col.key] = map;
    }
    return ranks;
  }, [columns, rows]);

  const onSort = (sortKey: SortKey) => {
    setSortState((current) => {
      if (!current || current.key !== sortKey) {
        return { key: sortKey, direction: defaultSortDirection(sortKey) };
      }
      return {
        key: sortKey,
        direction: current.direction === "asc" ? "desc" : "asc",
      };
    });
  };

  const getSortIndicator = (sortKey: SortKey) => {
    if (sortState?.key !== sortKey) return "\u25B4\u25BE";
    return sortState.direction === "asc" ? "\u25B2" : "\u25BC";
  };

  const getSortAria = (
    sortKey: SortKey,
  ): "ascending" | "descending" | "none" => {
    if (sortState?.key !== sortKey) return "none";
    return sortState.direction === "asc" ? "ascending" : "descending";
  };

  const sortedRows = useMemo(() => {
    const nextRows = [...rows];
    nextRows.sort((a, b) => {
      if (sortState?.key === "player") {
        const byPlayer = a.policyLabel.localeCompare(b.policyLabel, undefined, {
          sensitivity: "base",
        });
        if (byPlayer !== 0)
          return sortState.direction === "asc" ? byPlayer : -byPlayer;
      } else if (sortState?.key === "entered" && showEnteredColumn) {
        const byEntered = a.enteredAt.localeCompare(b.enteredAt);
        if (byEntered !== 0)
          return sortState.direction === "asc" ? byEntered : -byEntered;
      } else if (sortState?.key?.startsWith(stageSortPrefix)) {
        const poolName = sortState.key.slice(stageSortPrefix.length);
        const aScore = a.stages[poolName]?.mean ?? undefined;
        const bScore = b.stages[poolName]?.mean ?? undefined;
        const byStage = compareMissingLast(aScore, bScore, sortState.direction);
        if (byStage !== 0) return byStage;
      }

      return a.defaultRank - b.defaultRank;
    });
    return nextRows;
  }, [rows, showEnteredColumn, sortState]);

  return (
    <Table theme="ink">
      <TableHeader>
        <TH className="w-6" />
        <TH className="text-center">
          <div className="inline-flex flex-col items-center gap-0.5">
            <span>Show</span>
            <div className="inline-flex items-center gap-1">
              <button
                type="button"
                onClick={() => setFocusedPolicyIds(allPolicyIds)}
                disabled={allPolicyIds.length === 0 || hasAllPoliciesFocused}
                className={clsx(
                  "cursor-pointer border-0 bg-transparent p-0 text-[10px]",
                  hasAllPoliciesFocused
                    ? "text-foreground"
                    : "text-foreground-muted hover:text-foreground disabled:text-foreground-muted disabled:cursor-default",
                )}
                title="Focus all policies"
                aria-label="Focus all policies"
              >
                all
              </button>
              <button
                type="button"
                onClick={() => setFocusedPolicyIds([])}
                disabled={!hasFocusedPolicies}
                className="text-foreground-muted hover:text-foreground disabled:text-foreground-muted cursor-pointer border-0 bg-transparent p-0 text-sm leading-none disabled:cursor-default"
                title="Clear focused policies"
                aria-label="Clear focused policies"
              >
                ×
              </button>
            </div>
          </div>
        </TH>
        <TH className="text-left" aria-sort={getSortAria("player")}>
          <button
            type="button"
            onClick={() => onSort("player")}
            className="font-inherit inline-flex cursor-pointer items-center gap-0.5 border-0 bg-transparent p-0 text-inherit"
          >
            <span>Player</span>
            <span className="text-foreground-muted text-[10px]">
              {getSortIndicator("player")}
            </span>
          </button>
        </TH>
        {showEnteredColumn ? (
          <TH className="text-left" aria-sort={getSortAria("entered")}>
            <button
              type="button"
              onClick={() => onSort("entered")}
              className="font-inherit inline-flex cursor-pointer items-center gap-0.5 border-0 bg-transparent p-0 text-inherit"
            >
              <span>Entered</span>
              <span className="text-foreground-muted text-[10px]">
                {getSortIndicator("entered")}
              </span>
            </button>
          </TH>
        ) : null}
        {columns.map((column) => {
          const sortKey = `${stageSortPrefix}${column.key}` as SortKey;
          return (
            <TH
              key={column.key}
              aria-sort={getSortAria(sortKey)}
              className={clsx(
                "text-right",
                column.selected
                  ? "bg-ink-navy/10 text-ink-navy dark:bg-ink-navy/20 dark:text-ink-navy"
                  : "",
              )}
            >
              <button
                type="button"
                onClick={() => onSort(sortKey)}
                className="font-inherit inline-flex cursor-pointer items-center gap-0.5 border-0 bg-transparent p-0 text-inherit"
              >
                <span>{column.label}</span>
                <span className="text-foreground-muted text-[10px]">
                  {getSortIndicator(sortKey)}
                </span>
              </button>
            </TH>
          );
        })}
        {isSoftmaxAdmin && <TH className="text-center">Admin</TH>}
      </TableHeader>
      <TableBody>
        {(() => {
          let firstHighlightedAssigned = false;
          return sortedRows.flatMap((row) => {
            const isFocused = focusedPolicyIdSet.has(row.policyId);
            const isHighlighted = highlightedPolicyIdSet.has(row.policyId);
            const isExpanded = expandedIds.has(row.policyId);
            const focusColor = getPolicyColor(row.defaultRank);
            const rowId =
              isHighlighted &&
              !firstHighlightedAssigned &&
              firstHighlightedRowId
                ? ((firstHighlightedAssigned = true), firstHighlightedRowId)
                : undefined;

            const elements = [
              <TR
                key={row.policyId}
                id={rowId}
                className={clsx(
                  isHighlighted && "bg-ink-navy/5 dark:bg-ink-navy/10",
                )}
              >
                <TD
                  className="cursor-pointer !px-1 text-center select-none"
                  onClick={() => {
                    setExpandedIds((prev) => {
                      const next = new Set(prev);
                      if (next.has(row.policyId)) {
                        next.delete(row.policyId);
                      } else {
                        next.add(row.policyId);
                      }
                      return next;
                    });
                  }}
                >
                  <span className="text-foreground-muted text-xs">
                    {isExpanded ? "\u25BC" : "\u25B6"}
                  </span>
                </TD>
                <TD className="text-center">
                  <button
                    type="button"
                    onClick={() => toggleFocusedPolicy(row.policyId)}
                    className={clsx(
                      "inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded border text-[11px] leading-none transition-colors",
                      isFocused
                        ? "text-white"
                        : "border-border-subtle hover:border-foreground-muted hover:text-foreground-muted text-transparent",
                    )}
                    style={
                      isFocused
                        ? {
                            backgroundColor: focusColor,
                            borderColor: focusColor,
                          }
                        : undefined
                    }
                    title={
                      isFocused
                        ? `Unfocus ${row.policyLabel}`
                        : `Focus ${row.policyLabel}`
                    }
                    aria-label={
                      isFocused
                        ? `Unfocus ${row.policyLabel}`
                        : `Focus ${row.policyLabel}`
                    }
                  >
                    ✓
                  </button>
                </TD>
                <TD className="text-left">
                  <div className="flex items-center gap-2">
                    <StyledLink
                      href={policyVersionRoute(row.policyId)}
                      className="font-medium"
                    >
                      {row.policyLabel}
                    </StyledLink>
                    {isHighlighted && (
                      <span className="bg-ink-navy/10 text-ink-navy dark:bg-ink-navy/30 dark:text-ink-navy rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase">
                        You
                      </span>
                    )}
                  </div>
                </TD>
                {showEnteredColumn ? (
                  <TD className="text-foreground-muted text-left text-sm">
                    {row.enteredAtLabel}
                  </TD>
                ) : null}
                {columns.map((column) => {
                  const stage = row.stages[column.key];
                  if (!stage || !stage.hasPool) {
                    return (
                      <TD
                        key={column.key}
                        className={clsx(
                          "text-foreground-muted text-right",
                          column.selected ? "bg-ink-navy/10" : "",
                        )}
                      >
                        -
                      </TD>
                    );
                  }

                  const rankInfo = stageRanks[column.key]?.get(row.policyId);
                  const p95 =
                    stage.percentiles?.[95] ??
                    stage.percentiles?.["95" as unknown as number];
                  const scoreStr =
                    p95 != null
                      ? formatVoR(p95)
                      : stage.mean !== null
                        ? formatVoR(stage.mean)
                        : null;

                  return (
                    <TD
                      key={column.key}
                      className={clsx(
                        "text-right",
                        column.selected ? "bg-ink-navy/10" : "",
                      )}
                    >
                      <div className="flex flex-col items-end gap-0.5">
                        {scoreStr ? (
                          <span className="font-mono text-sm font-medium">
                            {scoreStr}{" "}
                            <span className="text-foreground-muted text-xs font-normal">
                              p95
                            </span>
                          </span>
                        ) : (
                          <span className="text-foreground-muted text-sm">
                            -
                          </span>
                        )}
                        {stage.percentiles && (
                          <PercentileBar percentiles={stage.percentiles} />
                        )}
                        {rankInfo && (
                          <span className="text-foreground-muted text-xs">
                            #{rankInfo.rank}{" "}
                            <span className="text-foreground-subtle">
                              of {rankInfo.total}
                            </span>
                          </span>
                        )}
                        {stage.pending > 0 && (
                          <span className="text-ink-sage dark:text-ink-sage text-xs">
                            {stage.pending} playing
                          </span>
                        )}
                        {stage.failed > 0 && (
                          <span className="text-ink-terracotta text-xs">
                            {stage.failed} failed
                          </span>
                        )}
                      </div>
                    </TD>
                  );
                })}
                {isSoftmaxAdmin && (
                  <TD className="text-center">
                    <RetirePolicyButton
                      seasonName={seasonName}
                      policyId={row.policyId}
                      policyLabel={row.policyLabel}
                    />
                  </TD>
                )}
              </TR>,
            ];

            if (isExpanded) {
              elements.push(
                <TR key={`${row.policyId}-detail`}>
                  <TD colSpan={totalColumns} className="!p-0">
                    <div
                      className="bg-surface-alt border-border grid gap-4 border-t px-6 py-3"
                      style={{
                        gridTemplateColumns: `repeat(${columns.length}, 1fr)`,
                      }}
                    >
                      {columns.map((col) => {
                        const stage = row.stages[col.key];
                        if (!stage?.hasPool) {
                          return <div key={col.key} />;
                        }
                        const p10 = stage.percentiles?.[10];
                        const p90 = stage.percentiles?.[90];
                        return (
                          <div
                            key={col.key}
                            className="flex flex-col items-end gap-1 text-right"
                          >
                            <span className="text-foreground-muted text-xs font-semibold">
                              {col.label}
                            </span>
                            {stage.percentiles && (
                              <PercentileBar percentiles={stage.percentiles} />
                            )}
                            {p10 !== undefined && p90 !== undefined && (
                              <span className="text-foreground-muted font-mono text-xs">
                                [{p10.toPrecision(3)}, {p90.toPrecision(3)}]
                              </span>
                            )}
                            {stage.stddev !== null && (
                              <span className="text-foreground-muted font-mono text-xs">
                                &sigma; = {stage.stddev.toPrecision(3)}
                              </span>
                            )}
                            <StyledLink
                              href={matchesRoute(seasonName, {
                                pool_names: [col.key],
                                policy_version_ids: [row.policyId],
                              })}
                              className="text-foreground-muted text-xs"
                            >
                              {stage.completed} completed
                              {stage.failed > 0 && `, ${stage.failed} failed`}
                              {stage.pending > 0 &&
                                `, ${stage.pending} pending`}
                            </StyledLink>
                          </div>
                        );
                      })}
                    </div>
                  </TD>
                </TR>,
              );
            }

            return elements;
          });
        })()}
      </TableBody>
    </Table>
  );
}
