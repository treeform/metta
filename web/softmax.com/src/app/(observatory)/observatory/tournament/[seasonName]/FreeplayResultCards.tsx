"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { PercentileSparkChart } from "@observatory/components/PercentileSparkChart";
import type { FreeplayResultEntry } from "@observatory/lib/api";

import { getFreeplayPaginationItems } from "./freeplayPagination";

const POLICIES_PAGE_SIZE = 12;

const STORAGE_KEY_OWNER = "freeplay-owner-filter-v2";
const STORAGE_KEY_VERSIONS = "freeplay-versions-filter-v2";
const STORAGE_KEY_HIDE_FAILED = "freeplay-hide-failed-v2";
const STORAGE_KEY_SORT = "freeplay-sort-v2";

type OwnerFilter = "yours" | "all";
type SortOrder = "recent" | "stage" | "performance";

const DEFAULT_OWNER_FILTER: OwnerFilter = "all";
const DEFAULT_HIDE_FAILED = true;
const DEFAULT_SORT_ORDER: SortOrder = "recent";

function readStorage(key: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return localStorage.getItem(key) ?? fallback;
}

function FreeplayResultCard({
  entry,
  selected,
  onClick,
}: {
  entry: FreeplayResultEntry;
  selected: boolean;
  onClick: () => void;
}) {
  const { leaderboard: lb, freeplay: fp } = entry;
  const isInEntryPool = fp.pool !== "competition";
  const percentiles = lb.score_percentiles ?? {};
  const percentileValues = Object.values(percentiles);
  const poolMin =
    percentileValues.length > 0 ? Math.min(...percentileValues) : 0;
  const poolMax =
    percentileValues.length > 0 ? Math.max(...percentileValues) : 1;

  return (
    <button
      type="button"
      onClick={onClick}
      className={`border-border bg-surface flex w-full cursor-pointer flex-col gap-1.5 rounded-md border px-3 py-2 text-left transition-all ${selected ? "ring-2 ring-blue-500" : "hover:border-blue-400/50"}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-sm font-medium text-blue-500">
          {lb.policy.name}:v{lb.policy.version}
        </span>
        <div className="flex shrink-0 items-center gap-1.5">
          {fp.entered_at && (
            <span className="text-[10px] text-white/30">
              {new Date(fp.entered_at).toLocaleDateString("en-US", {
                month: "short",
                day: "numeric",
              })}
            </span>
          )}
          {fp.retired ? (
            <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800 dark:bg-red-900/30 dark:text-red-400">
              Retired
            </span>
          ) : isInEntryPool ? (
            <span className="rounded-full bg-yellow-100 px-2 py-0.5 text-xs font-medium text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400">
              Qualifying
            </span>
          ) : fp.matches_remaining > 0 ? (
            <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-800 dark:bg-blue-900/30 dark:text-blue-400">
              Playing
            </span>
          ) : null}
        </div>
      </div>
      <div className="flex items-center gap-2">
        {lb.matches > 0 ? (
          <span className="font-mono text-xs">
            {lb.score.toPrecision(4)}
            {lb.score_stddev != null && (
              <span className="text-foreground-muted">
                {" "}
                +/- {lb.score_stddev.toPrecision(3)}
              </span>
            )}
          </span>
        ) : (
          <span className="text-foreground-muted text-xs">
            {fp.failed > 0 ? `${fp.failed} failed` : "pending"}
          </span>
        )}
        {percentileValues.length > 0 && (
          <PercentileSparkChart
            percentiles={percentiles}
            poolMin={poolMin}
            poolMax={poolMax}
          />
        )}
        <span className="text-foreground-muted ml-auto flex gap-1.5 text-xs">
          {lb.matches > 0 && <span>{lb.matches} done</span>}
          {fp.matches_remaining > 0 && <span>{fp.matches_remaining} left</span>}
          {fp.failed > 0 && (
            <span className="text-red-400">{fp.failed} fail</span>
          )}
        </span>
      </div>
    </button>
  );
}

function CardGrid({
  entries,
  selectedId,
  onSelect,
}: {
  entries: FreeplayResultEntry[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (entries.length === 0) return null;
  return (
    <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
      {entries.map((entry) => (
        <FreeplayResultCard
          key={entry.leaderboard.policy.id}
          entry={entry}
          selected={selectedId === entry.leaderboard.policy.id}
          onClick={() => onSelect(entry.leaderboard.policy.id)}
        />
      ))}
    </div>
  );
}

function SegmentedControl({
  options,
  value,
  onChange,
  ariaLabel,
}: {
  options: { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
  ariaLabel: string;
}) {
  const activeIndex = Math.max(
    0,
    options.findIndex((opt) => opt.value === value),
  );

  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className="border-border bg-surface-alt/80 relative inline-grid shrink-0 rounded-full border p-[3px] text-[11px] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
      style={{
        gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`,
      }}
    >
      <div
        aria-hidden
        className="pointer-events-none absolute top-[3px] bottom-[3px] rounded-full bg-white/92 shadow-[0_1px_2px_rgba(15,23,42,0.06),0_8px_18px_-18px_rgba(37,99,235,0.35)] ring-1 ring-blue-400/10 transition-[left,width] duration-200 dark:bg-slate-900/88"
        style={{
          left: `calc(3px + (${activeIndex} * ((100% - 6px) / ${options.length})))`,
          width: `calc((100% - 6px) / ${options.length})`,
        }}
      />
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          aria-pressed={value === opt.value}
          onClick={() => onChange(opt.value)}
          className={`text-foreground-muted relative z-10 min-w-0 appearance-none rounded-full border-0 bg-transparent px-3 py-1 text-[12px] font-medium whitespace-nowrap shadow-none transition-colors outline-none focus-visible:ring-2 focus-visible:ring-blue-500/25 focus-visible:ring-offset-0 ${
            value === opt.value
              ? "text-blue-600 dark:text-blue-300"
              : "hover:text-foreground"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

function ControlGroup({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="flex shrink-0 flex-col gap-0.5">
      <span className="text-foreground-muted/80 px-1 text-[9px] font-medium tracking-[0.14em] uppercase">
        {label}
      </span>
      {children}
    </div>
  );
}

const SORT_OPTIONS: { value: SortOrder; label: string }[] = [
  { value: "recent", label: "Recent" },
  { value: "stage", label: "Stage" },
  { value: "performance", label: "Score" },
];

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
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    if (mounted) return;
    setMounted(true);
    const stored = localStorage.getItem(STORAGE_KEY_VERSIONS);
    if (stored === "all_versions" && !searchParams.has("all_versions")) {
      const params = new URLSearchParams(searchParams.toString());
      params.set("all_versions", "true");
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    }
  }, [mounted, searchParams, router, pathname]);

  const selectedId = searchParams.get("policy_version_ids") ?? null;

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

  const [ownerFilter, setOwnerFilter] = useState<OwnerFilter>(() => {
    return readStorage(STORAGE_KEY_OWNER, DEFAULT_OWNER_FILTER) as OwnerFilter;
  });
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
    localStorage.setItem(STORAGE_KEY_OWNER, ownerFilter);
  }, [ownerFilter]);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_HIDE_FAILED, String(hideFailed));
  }, [hideFailed]);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_SORT, sortOrder);
  }, [sortOrder]);

  const filtered = useMemo(() => {
    let base =
      ownerFilter === "yours" ? myPolicies : [...myPolicies, ...otherPolicies];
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
  }, [
    ownerFilter,
    myPolicies,
    otherPolicies,
    searchValue,
    hideFailed,
    sortOrder,
  ]);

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
      <div className="flex flex-col gap-2 2xl:flex-row 2xl:items-end">
        <div className="min-w-0 flex-1 2xl:max-w-[12rem]">
          <label
            htmlFor="freeplay-policy-search"
            className="text-foreground-muted/80 mb-1 block px-1 text-[9px] font-medium tracking-[0.14em] uppercase"
          >
            Search
          </label>
          <input
            id="freeplay-policy-search"
            type="text"
            value={searchValue}
            onChange={(e) => {
              setSearchValue(e.target.value);
              setPage(0);
            }}
            placeholder="Search"
            className="border-border bg-surface text-foreground placeholder:text-foreground-muted w-full min-w-0 rounded-lg border px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <div className="flex flex-wrap items-end gap-2 2xl:ml-auto">
          <div className="flex flex-wrap items-end gap-2">
            <ControlGroup label="Owner">
              <SegmentedControl
                ariaLabel="Owner filter"
                options={[
                  { value: "all", label: "All" },
                  { value: "yours", label: "Yours" },
                ]}
                value={ownerFilter}
                onChange={(v) => {
                  setOwnerFilter(v as OwnerFilter);
                  localStorage.setItem(STORAGE_KEY_OWNER, v);
                  setPage(0);
                }}
              />
            </ControlGroup>
            <ControlGroup label="Versions">
              <SegmentedControl
                ariaLabel="Version filter"
                options={[
                  { value: "latest", label: "Latest" },
                  { value: "all_versions", label: "All versions" },
                ]}
                value={allVersions ? "all_versions" : "latest"}
                onChange={(v) => {
                  localStorage.setItem(STORAGE_KEY_VERSIONS, v);
                  updateParams({
                    all_versions: v === "all_versions" ? "true" : null,
                  });
                }}
              />
            </ControlGroup>
            <ControlGroup label="Failed">
              <SegmentedControl
                ariaLabel="Failed results filter"
                options={[
                  { value: "show", label: "Show" },
                  { value: "hide", label: "Hide" },
                ]}
                value={hideFailed ? "hide" : "show"}
                onChange={(v) => {
                  setHideFailed(v === "hide");
                  setPage(0);
                }}
              />
            </ControlGroup>
          </div>
          <div className="border-border-subtle flex flex-col gap-0.5 2xl:ml-1 2xl:border-l 2xl:pl-2">
            <span className="text-foreground-muted/80 px-1 text-[9px] font-medium tracking-[0.14em] uppercase">
              Sort by
            </span>
            <SegmentedControl
              ariaLabel="Sort order"
              options={SORT_OPTIONS}
              value={sortOrder}
              onChange={(v) => {
                setSortOrder(v as SortOrder);
                setPage(0);
              }}
            />
          </div>
        </div>
      </div>

      {visible.length === 0 && (
        <div className="text-foreground-muted py-8 text-center text-sm">
          {searchValue
            ? "No policies match your search."
            : "No policies found."}
        </div>
      )}

      <CardGrid
        entries={visible}
        selectedId={selectedId}
        onSelect={handleSelect}
      />

      {totalPages > 1 && (
        <div className="flex flex-wrap items-center justify-center gap-2 rounded-2xl border border-white/8 bg-white/[0.03] px-3 py-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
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
                      ? "border-blue-400/50 bg-blue-500 text-white shadow-[0_12px_28px_-18px_rgba(59,130,246,0.95)]"
                      : "border-border bg-surface text-foreground-muted hover:text-foreground hover:bg-surface-alt hover:border-blue-400/25"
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
          <span className="text-foreground-muted text-xs font-medium">
            Page {safePage + 1} of {totalPages}
          </span>
        </div>
      )}
    </div>
  );
}
