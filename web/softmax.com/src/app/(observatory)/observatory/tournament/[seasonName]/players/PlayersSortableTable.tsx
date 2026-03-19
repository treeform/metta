"use client";

import clsx from "clsx";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { use, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { matchesRoute, policyVersionRoute } from "@observatory/lib/routes";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";

import { getPolicyColor } from "./policyColor";
import { compareMissingLast, type ScoreSortDirection } from "./scoreSort";
import { useFocusedPolicies } from "./useFocusedPolicies";

function PercentileSparkChart({
  percentiles,
  poolMin,
  poolMax,
}: {
  percentiles: Record<number, number>;
  poolMin: number;
  poolMax: number;
}) {
  const keys = Object.keys(percentiles)
    .map(Number)
    .sort((a, b) => a - b);
  if (keys.length === 0) return null;

  const [hoveredKey, setHoveredKey] = useState<number | null>(null);
  const range = poolMax - poolMin || 1;
  const h = 20;

  return (
    <div className="inline-flex items-end" style={{ height: h, gap: 1 }}>
      {keys.map((k) => {
        const barH = Math.max(
          2,
          ((percentiles[k] - poolMin) / range) * (h - 2),
        );
        return (
          <div
            key={k}
            className="relative cursor-default"
            onMouseEnter={() => setHoveredKey(k)}
            onMouseLeave={() => setHoveredKey(null)}
          >
            <div
              className={clsx(
                "rounded-sm bg-blue-400 transition-opacity",
                hoveredKey === null
                  ? "opacity-60"
                  : hoveredKey === k
                    ? "opacity-100"
                    : "opacity-30",
              )}
              style={{ height: barH, width: 4 }}
            />
            {hoveredKey === k && (
              <div
                className="pointer-events-none absolute bottom-full left-1/2 z-50 mb-1 -translate-x-1/2 rounded px-2 py-1 font-mono text-xs whitespace-nowrap text-white shadow-lg"
                style={{ backgroundColor: "rgba(17, 24, 39, 0.97)" }}
              >
                p{k}: {percentiles[k].toPrecision(3)}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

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
        className="cursor-pointer rounded border border-red-300 bg-transparent px-2 py-0.5 text-xs text-red-600 transition-colors hover:bg-red-50 disabled:cursor-default disabled:opacity-50 dark:border-red-700 dark:text-red-400 dark:hover:bg-red-950/30"
      >
        {retiring ? "..." : "Retire"}
      </button>
      {error && <span className="text-[10px] text-red-600">{error}</span>}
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
  seasonName,
  hasTournamentProgress,
  showEnteredColumn,
  columns,
  rows,
}: PlayersSortableTableProps) {
  const { isSoftmaxAdmin } = use(AppContext);
  const pathname = usePathname();
  const mode: SeasonTabMode = pathname.startsWith("/observatory/freeplay")
    ? "freeplay"
    : "tournament";
  const [sortState, setSortState] = useState<SortState>(null);
  const allPolicyIds = useMemo(() => rows.map((row) => row.policyId), [rows]);
  const {
    focusedPolicyIds,
    focusedPolicyIdSet,
    hasFocusedPolicies,
    setFocusedPolicyIds,
    toggleFocusedPolicy,
  } = useFocusedPolicies({
    validPolicyIds: allPolicyIds,
    orderedPolicyIds: allPolicyIds,
  });
  const hasAllPoliciesFocused =
    rows.length > 0 && focusedPolicyIds.length === rows.length;

  const poolPercentileRanges = useMemo(() => {
    const ranges: Record<string, { min: number; max: number }> = {};
    for (const col of columns) {
      const allValues: number[] = [];
      for (const row of rows) {
        const p = row.stages[col.key]?.percentiles;
        if (p) allValues.push(...Object.values(p));
      }
      if (allValues.length > 0) {
        ranges[col.key] = {
          min: Math.min(...allValues),
          max: Math.max(...allValues),
        };
      }
    }
    return ranges;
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
    <Table>
      <TableHeader>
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
                  ? "bg-blue-100 text-blue-800 dark:bg-blue-950/40 dark:text-blue-200"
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
        {sortedRows.map((row) => {
          const isFocused = focusedPolicyIdSet.has(row.policyId);
          const focusColor = getPolicyColor(row.defaultRank);

          return (
            <TR key={row.policyId}>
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
                <StyledLink
                  href={policyVersionRoute(row.policyId)}
                  className="font-medium"
                >
                  {row.policyLabel}
                </StyledLink>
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
                        column.selected ? "bg-blue-950/10" : "",
                      )}
                    >
                      -
                    </TD>
                  );
                }

                return (
                  <TD
                    key={column.key}
                    className={clsx(
                      "text-right",
                      column.selected ? "bg-blue-950/10" : "",
                    )}
                  >
                    <div className="flex flex-col items-end gap-0.5 text-right">
                      <span className="font-mono text-sm">
                        {stage.mean !== null ? stage.mean.toPrecision(4) : "-"}
                        {stage.mean !== null && stage.stddev !== null && (
                          <span className="text-foreground-muted ml-1 text-xs">
                            {"\u00B1"}
                            {stage.stddev.toPrecision(2)}
                          </span>
                        )}
                      </span>
                      {stage.percentiles &&
                        Object.keys(stage.percentiles).length > 0 &&
                        poolPercentileRanges[column.key] && (
                          <PercentileSparkChart
                            percentiles={stage.percentiles}
                            poolMin={poolPercentileRanges[column.key].min}
                            poolMax={poolPercentileRanges[column.key].max}
                          />
                        )}
                      <Link
                        href={matchesRoute(seasonName, {
                          stage: hasTournamentProgress ? column.key : undefined,
                          pool_names: hasTournamentProgress
                            ? undefined
                            : [column.key],
                          policy_version_ids: [row.policyId],
                          mode,
                        })}
                        className="text-foreground-muted cursor-pointer text-xs no-underline transition-colors hover:text-blue-600 dark:hover:text-blue-400"
                      >
                        {stage.completed} matches
                        {stage.failed > 0 && `, ${stage.failed} failed`}
                        {stage.pending > 0 && `, ${stage.pending} pending`}
                      </Link>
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
            </TR>
          );
        })}
      </TableBody>
    </Table>
  );
}
