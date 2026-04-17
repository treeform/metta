"use client";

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
import { formatVoR } from "@observatory/utils/formatVoR";

import { getFreeplayPaginationItems } from "./freeplayPagination";

const POLICIES_PAGE_SIZE = 25;

const STORAGE_KEY_HIDE_FAILED = "freeplay-hide-failed-v2";
const STORAGE_KEY_SORT = "freeplay-sort-v2";

type SortOrder = "recent" | "stage" | "performance";

const DEFAULT_HIDE_FAILED = true;
const DEFAULT_SORT_ORDER: SortOrder = "performance";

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
  const isInEntryPool = fp.pool !== "competition";

  if (fp.retired) {
    return (
      <span className="bg-ink-terracotta/10 text-ink-terracotta rounded-full px-2 py-0.5 text-[10px] font-medium">
        Retired
      </span>
    );
  }
  if (isInEntryPool) {
    return (
      <span className="bg-ink-gold/10 text-ink-gold rounded-full px-2 py-0.5 text-[10px] font-medium">
        Qualifying
      </span>
    );
  }
  if (fp.matches_remaining > 0) {
    return (
      <span className="bg-ink-navy/10 text-ink-navy dark:bg-ink-navy/20 dark:text-ink-navy rounded-full px-2 py-0.5 text-[10px] font-medium">
        Playing
      </span>
    );
  }
  if (lb.matches > 0) {
    return (
      <span className="bg-surface-alt text-foreground-muted rounded-full px-2 py-0.5 text-[10px] font-medium">
        Idle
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
  const allPolicies = useMemo(
    () => [...myPolicies, ...otherPolicies],
    [myPolicies, otherPolicies],
  );
  // Compute ranks from score (descending) since the API assigns them in arbitrary order
  const rankByPolicyId = useMemo(() => {
    const sorted = [...allPolicies].sort(
      (a, b) => b.leaderboard.score - a.leaderboard.score,
    );
    const map = new Map<string, number>();
    for (let i = 0; i < sorted.length; i++) {
      map.set(sorted[i].leaderboard.policy.id, i + 1);
    }
    return map;
  }, [allPolicies]);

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
            <TH
              className="w-16"
              sorted={sortOrder === "performance"}
              onSort={() => {
                setSortOrder("performance");
                setPage(0);
              }}
            >
              Rank
            </TH>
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
              className="text-right"
              sorted={sortOrder === "performance"}
              onSort={() => {
                setSortOrder("performance");
                setPage(0);
              }}
            >
              VoR
            </TH>
            <TH className="text-right">Matches</TH>
            <TH className="w-24 text-right">Status</TH>
          </TableHeader>
          <TableBody>
            {visible.map((entry) => {
              const { leaderboard: lb, freeplay: fp } = entry;
              const isMine = myPolicyIdSet.has(lb.policy.id);
              const isSelected = selectedId === lb.policy.id;
              return (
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
                  <TD className="font-medium">
                    {rankByPolicyId.get(lb.policy.id) ?? "—"}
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
                  </TD>
                  <TD className="text-right font-mono text-sm">
                    {lb.matches > 0 ? (
                      formatVoR(lb.score)
                    ) : (
                      <span className="text-foreground-muted">
                        {fp.failed > 0 ? `${fp.failed} failed` : "pending"}
                      </span>
                    )}
                  </TD>
                  <TD className="text-foreground-muted text-right text-sm">
                    {lb.matches > 0 && <span>{lb.matches}</span>}
                    {fp.matches_remaining > 0 && (
                      <span className="text-foreground-muted">
                        {lb.matches > 0 ? " + " : ""}
                        {fp.matches_remaining} left
                      </span>
                    )}
                  </TD>
                  <TD className="text-right">
                    <StatusBadge entry={entry} />
                  </TD>
                </TR>
              );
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
