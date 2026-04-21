"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { FreeplayResultEntry } from "@observatory/lib/api";
import { matchesRoute, policyVersionRoute } from "@observatory/lib/routes";
import { formatRelativeTime } from "@observatory/utils/datetime";
import { formatVoR } from "@observatory/utils/formatVoR";

import { getFreeplayPaginationItems } from "./freeplayPagination";
import { PercentileBar } from "./PercentileBar";

const POLICIES_PAGE_SIZE = 25;

const STORAGE_KEY_HIDE_FAILED = "freeplay-hide-failed-v2";
const STORAGE_KEY_SORT = "freeplay-sort-v2";

type SortOrder = "recent" | "stage" | "performance";

const DEFAULT_HIDE_FAILED = false;
const DEFAULT_SORT_ORDER: SortOrder = "recent";

function readStorage(key: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return localStorage.getItem(key) ?? fallback;
}

function ViewModeButtons({
  allVersions,
  onSwitch,
}: {
  allVersions: boolean;
  onSwitch: (allVersions: boolean) => void;
}) {
  return (
    <div className="border-border inline-flex overflow-hidden rounded-lg border text-xs font-medium">
      <button
        type="button"
        onClick={() => onSwitch(false)}
        className={`px-3 py-1.5 transition-colors ${
          !allVersions
            ? "bg-foreground text-background"
            : "text-foreground-muted hover:text-foreground"
        }`}
      >
        Live
      </button>
      <button
        type="button"
        onClick={() => onSwitch(true)}
        className={`border-border border-l px-3 py-1.5 transition-colors ${
          allVersions
            ? "bg-foreground text-background"
            : "text-foreground-muted hover:text-foreground"
        }`}
      >
        All Time
      </button>
    </div>
  );
}

function StatusBadge({ entry }: { entry: FreeplayResultEntry }) {
  const { freeplay: fp, leaderboard: lb } = entry;

  if (fp.retired) {
    return (
      <span className="bg-ink-terracotta/10 text-ink-terracotta rounded-full px-2 py-0.5 text-[10px] font-medium">
        Retired
      </span>
    );
  }
  if (fp.pool !== "competition") {
    return (
      <span className="bg-ink-gold/10 text-ink-gold rounded-full px-2 py-0.5 text-[10px] font-medium">
        Qualifying
      </span>
    );
  }
  if (fp.matches_remaining > 0) {
    return (
      <span className="bg-ink-navy/10 text-ink-navy dark:bg-ink-navy/20 dark:text-ink-navy rounded-full px-2 py-0.5 text-[10px] font-medium">
        Active
      </span>
    );
  }
  if (lb.matches > 0) {
    return (
      <span className="bg-ink-sage/10 text-ink-sage rounded-full px-2 py-0.5 text-[10px] font-medium">
        Complete
      </span>
    );
  }
  return null;
}

const STAGE_ORDER: Record<string, number> = {
  competition: 0,
  entry: 1,
};

function sortEntries(
  entries: FreeplayResultEntry[],
  order: SortOrder,
): FreeplayResultEntry[] {
  const sorted = [...entries];
  switch (order) {
    case "recent":
      sorted.sort((a, b) => {
        const aTime = a.freeplay.entered_at
          ? new Date(a.freeplay.entered_at).getTime()
          : 0;
        const bTime = b.freeplay.entered_at
          ? new Date(b.freeplay.entered_at).getTime()
          : 0;
        return bTime - aTime;
      });
      break;
    case "stage":
      sorted.sort((a, b) => {
        const aStage = STAGE_ORDER[a.freeplay.pool] ?? 99;
        const bStage = STAGE_ORDER[b.freeplay.pool] ?? 99;
        if (aStage !== bStage) return aStage - bStage;
        return b.leaderboard.score - a.leaderboard.score;
      });
      break;
    case "performance":
      sorted.sort((a, b) => b.leaderboard.score - a.leaderboard.score);
      break;
  }
  return sorted;
}

export function FreeplayResultCards({
  seasonName,
  myPolicies,
  otherPolicies,
  allVersions,
}: {
  seasonName: string;
  myPolicies: FreeplayResultEntry[];
  otherPolicies: FreeplayResultEntry[];
  allVersions: boolean;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [searchValue, setSearchValue] = useState("");

  const selectedId = searchParams.get("policy_version_ids") ?? null;
  const myPolicyIdSet = useMemo(
    () => new Set(myPolicies.map((r) => r.leaderboard.policy.id)),
    [myPolicies],
  );
  const updateParams = useCallback(
    (updates: Record<string, string | null>) => {
      const params = new URLSearchParams(searchParams.toString());
      for (const [key, value] of Object.entries(updates)) {
        if (value) {
          params.set(key, value);
        } else {
          params.delete(key);
        }
      }
      params.delete("match_page");
      const query = params.toString();
      router.replace(`${pathname}${query ? `?${query}` : ""}`, {
        scroll: false,
      });
    },
    [router, pathname, searchParams],
  );

  const handleSelect = (id: string) => {
    updateParams({
      policy_version_ids: selectedId === id ? null : id,
    });
  };

  const [hideFailed, setHideFailed] = useState(
    () =>
      readStorage(STORAGE_KEY_HIDE_FAILED, String(DEFAULT_HIDE_FAILED)) ===
      "true",
  );
  const [sortOrder, setSortOrder] = useState<SortOrder>(
    () => readStorage(STORAGE_KEY_SORT, DEFAULT_SORT_ORDER) as SortOrder,
  );
  const [page, setPage] = useState(0);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_HIDE_FAILED, String(hideFailed));
  }, [hideFailed]);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_SORT, sortOrder);
  }, [sortOrder]);

  const filtered = useMemo(() => {
    let base = [...myPolicies, ...otherPolicies];
    if (searchValue) {
      const needle = searchValue.toLowerCase();
      base = base.filter((r) =>
        (r.leaderboard.policy.name ?? "").toLowerCase().includes(needle),
      );
    }
    if (hideFailed) {
      base = base.filter(
        (r) => r.freeplay.failed === 0 || r.leaderboard.matches > 0,
      );
    }
    return sortEntries(base, sortOrder);
  }, [myPolicies, otherPolicies, searchValue, hideFailed, sortOrder]);

  const totalPages = Math.max(
    1,
    Math.ceil(filtered.length / POLICIES_PAGE_SIZE),
  );

  useEffect(() => {
    if (page > totalPages - 1) {
      setPage(totalPages - 1);
    }
  }, [page, totalPages]);

  const safePage = Math.min(page, totalPages - 1);
  const paginationItems = useMemo(
    () => getFreeplayPaginationItems(safePage, totalPages),
    [safePage, totalPages],
  );
  const visible = useMemo(
    () =>
      filtered.slice(
        safePage * POLICIES_PAGE_SIZE,
        (safePage + 1) * POLICIES_PAGE_SIZE,
      ),
    [filtered, safePage],
  );

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <ViewModeButtons
          allVersions={allVersions}
          onSwitch={(showAll) => {
            updateParams({ all_versions: showAll ? "true" : null });
            setPage(0);
          }}
        />
        <input
          id="freeplay-policy-search"
          type="text"
          value={searchValue}
          onChange={(e) => {
            setSearchValue(e.target.value);
            setPage(0);
          }}
          placeholder="Search policies…"
          className="border-border bg-surface text-foreground placeholder:text-foreground-muted focus:ring-ink-navy/50 w-48 min-w-0 rounded-lg border px-3 py-1.5 text-sm outline-none focus:ring-2"
        />
        <label className="text-foreground-muted flex items-center gap-1.5 text-xs">
          <input
            type="checkbox"
            checked={hideFailed}
            onChange={(e) => setHideFailed(e.target.checked)}
            className="accent-ink-navy"
          />
          Hide failed
        </label>
      </div>

      {/* Leaderboard Table */}
      {visible.length === 0 ? (
        <div className="text-foreground-muted py-8 text-center text-sm">
          {searchValue
            ? "No policies match your search."
            : "No policies found."}
        </div>
      ) : (
        <Table theme="ink">
          <TableHeader>
            <TH className="w-6" />
            <TH
              sorted={sortOrder === "recent"}
              onSort={() => {
                setSortOrder("recent");
                setPage(0);
              }}
            >
              Policy
            </TH>
            <TH
              className="w-24"
              sorted={sortOrder === "stage"}
              onSort={() => {
                setSortOrder("stage");
                setPage(0);
              }}
            >
              Status
            </TH>
            <TH
              className="text-right"
              sorted={sortOrder === "performance"}
              onSort={() => {
                setSortOrder("performance");
                setPage(0);
              }}
            >
              Score
            </TH>
            <TH className="text-right">p10–p90</TH>
            <TH className="text-right">Matches</TH>
            <TH className="text-right">Remaining</TH>
          </TableHeader>
          <TableBody>
            {visible.flatMap((entry) => {
              const { leaderboard: lb, freeplay: fp } = entry;
              const isMine = myPolicyIdSet.has(lb.policy.id);
              const isSelected = selectedId === lb.policy.id;
              const isExpanded = expandedIds.has(lb.policy.id);
              const p10 =
                lb.score_percentiles?.[10] ?? lb.score_percentiles?.["10"];
              const p90 =
                lb.score_percentiles?.[90] ?? lb.score_percentiles?.["90"];
              const p95 =
                lb.score_percentiles?.[95] ?? lb.score_percentiles?.["95"];
              const elements = [
                <TR
                  key={lb.policy.id}
                  className={`cursor-pointer transition-colors ${
                    isSelected
                      ? "bg-ink-navy/10"
                      : isMine
                        ? "bg-ink-sage/5"
                        : "hover:bg-surface-alt"
                  }`}
                  onClick={() => handleSelect(lb.policy.id)}
                >
                  <TD
                    className="!px-1 text-center select-none"
                    onClick={(e) => {
                      e.stopPropagation();
                      setExpandedIds((prev) => {
                        const next = new Set(prev);
                        if (next.has(lb.policy.id)) {
                          next.delete(lb.policy.id);
                        } else {
                          next.add(lb.policy.id);
                        }
                        return next;
                      });
                    }}
                  >
                    <span className="text-foreground-muted text-xs">
                      {isExpanded ? "\u25BC" : "\u25B6"}
                    </span>
                  </TD>
                  <TD>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium">
                        {lb.policy.name}:v{lb.policy.version}
                      </span>
                      {isMine && (
                        <span className="bg-ink-sage/10 text-ink-sage rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase">
                          You
                        </span>
                      )}
                    </div>
                    <div className="text-foreground-muted mt-0.5 text-[10px]">
                      {fp.entered_at && (
                        <>entered {formatRelativeTime(fp.entered_at)}</>
                      )}
                      {fp.last_match_at && (
                        <>
                          {" "}
                          · last match {formatRelativeTime(fp.last_match_at)}
                        </>
                      )}
                    </div>
                  </TD>
                  <TD>
                    <StatusBadge entry={entry} />
                  </TD>
                  <TD className="text-right">
                    {lb.matches > 0 ? (
                      <div className="flex flex-col items-end gap-0.5">
                        <span className="font-mono text-sm font-medium">
                          {formatVoR(p95 != null ? p95 : lb.score)}{" "}
                          <span className="text-foreground-muted text-xs font-normal">
                            p95
                          </span>
                        </span>
                        {lb.score_percentiles && (
                          <PercentileBar percentiles={lb.score_percentiles} />
                        )}
                        {lb.score_stddev != null && (
                          <span className="text-foreground-muted text-[10px]">
                            ±{lb.score_stddev.toFixed(4)}
                          </span>
                        )}
                      </div>
                    ) : (
                      <span className="text-foreground-muted text-sm">
                        {fp.failed > 0 ? `${fp.failed} failed` : "pending"}
                      </span>
                    )}
                  </TD>
                  <TD className="text-foreground-muted text-right font-mono text-[11px]">
                    {p10 != null && p90 != null ? (
                      <>
                        {p10.toFixed(2)} – {p90.toFixed(2)}
                      </>
                    ) : (
                      <span className="text-foreground-muted">—</span>
                    )}
                  </TD>
                  <TD className="text-right text-sm">
                    <div className="flex flex-col items-end">
                      {lb.matches > 0 && <span>{lb.matches}</span>}
                      {fp.failed > 0 && (
                        <span className="text-ink-terracotta text-[10px]">
                          {fp.failed} failed
                        </span>
                      )}
                      {lb.matches === 0 && fp.failed === 0 && (
                        <span className="text-foreground-muted">—</span>
                      )}
                    </div>
                  </TD>
                  <TD className="text-right text-sm tabular-nums">
                    {fp.matches_remaining > 0 ? (
                      <span className="text-ink-navy font-medium">
                        {fp.matches_remaining}
                      </span>
                    ) : (
                      <span className="text-foreground-muted">0</span>
                    )}
                  </TD>
                </TR>,
              ];

              if (isExpanded) {
                elements.push(
                  <TR key={`${lb.policy.id}-detail`}>
                    <TD colSpan={7} className="!p-0">
                      <div className="bg-surface-alt border-border grid grid-cols-3 gap-6 border-t px-6 py-3">
                        <div className="flex flex-col gap-1">
                          <span className="text-foreground-muted text-xs font-semibold">
                            Score range
                          </span>
                          {p10 != null && p90 != null ? (
                            <span className="font-mono text-sm">
                              p10={p10.toFixed(2)} · p90={p90.toFixed(2)}
                            </span>
                          ) : (
                            <span className="text-foreground-muted text-sm">
                              —
                            </span>
                          )}
                          {lb.score_stddev != null && (
                            <span className="text-foreground-muted font-mono text-xs">
                              &sigma; = {lb.score_stddev.toFixed(4)}
                            </span>
                          )}
                        </div>
                        <div className="flex flex-col gap-1">
                          <span className="text-foreground-muted text-xs font-semibold">
                            Match breakdown
                          </span>
                          <span className="text-sm">
                            {lb.matches} completed
                            {fp.failed > 0 && (
                              <span className="text-ink-terracotta">
                                , {fp.failed} failed
                              </span>
                            )}
                          </span>
                          {fp.matches_remaining > 0 && (
                            <span className="text-ink-navy text-sm">
                              {fp.matches_remaining} remaining
                            </span>
                          )}
                        </div>
                        <div className="flex flex-col gap-1">
                          <span className="text-foreground-muted text-xs font-semibold">
                            Timeline
                          </span>
                          {fp.entered_at && (
                            <span className="text-sm">
                              Entered {formatRelativeTime(fp.entered_at)}
                            </span>
                          )}
                          {fp.last_match_at && (
                            <span className="text-sm">
                              Last match {formatRelativeTime(fp.last_match_at)}
                            </span>
                          )}
                          <Link
                            href={matchesRoute(seasonName, {
                              policy_version_ids: [lb.policy.id],
                              mode: "freeplay",
                            })}
                            onClick={(e) => e.stopPropagation()}
                            className="ink-link text-xs"
                          >
                            View matches →
                          </Link>
                        </div>
                      </div>
                    </TD>
                  </TR>,
                );
              }

              return elements;
            })}
          </TableBody>
        </Table>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex flex-wrap items-center justify-center gap-2 py-2">
          <button
            type="button"
            disabled={safePage === 0}
            onClick={() =>
              setPage((currentPage) => Math.max(0, currentPage - 1))
            }
            className="text-foreground border-border bg-surface hover:bg-surface-alt flex h-9 items-center rounded-xl border px-3 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-35"
          >
            Prev
          </button>
          <div className="flex flex-wrap items-center justify-center gap-1">
            {paginationItems.map((item) =>
              typeof item === "number" ? (
                <button
                  key={item}
                  type="button"
                  aria-current={item === safePage ? "page" : undefined}
                  onClick={() => setPage(item)}
                  className={`flex h-9 min-w-9 items-center justify-center rounded-xl border px-3 text-sm font-semibold transition-colors ${
                    item === safePage
                      ? "border-ink-navy/50 bg-ink-navy text-white"
                      : "border-border bg-surface text-foreground-muted hover:text-foreground hover:bg-surface-alt"
                  }`}
                >
                  {item + 1}
                </button>
              ) : (
                <span
                  key={item}
                  aria-hidden
                  className="text-foreground-muted flex h-9 min-w-7 items-center justify-center text-sm"
                >
                  ...
                </span>
              ),
            )}
          </div>
          <button
            type="button"
            disabled={safePage >= totalPages - 1}
            onClick={() =>
              setPage((currentPage) =>
                Math.min(totalPages - 1, currentPage + 1),
              )
            }
            className="text-foreground border-border bg-surface hover:bg-surface-alt flex h-9 items-center rounded-xl border px-3 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-35"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
