"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import { PercentileSparkChart } from "@observatory/components/PercentileSparkChart";
import type { FreeplayResultEntry } from "@observatory/lib/api";

const POLICIES_PAGE_SIZE = 12;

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
}: {
  options: { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="border-border flex shrink-0 rounded-lg border p-0.5 text-xs">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          onClick={() => onChange(opt.value)}
          className={`rounded-md px-3 py-1 font-medium transition-colors ${
            value === opt.value
              ? "bg-blue-500 text-white"
              : "text-white/50 hover:text-white/70"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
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

  const [ownerFilter, setOwnerFilter] = useState<"yours" | "all">(
    myPolicies.length > 0 ? "yours" : "all",
  );
  const [visibleCount, setVisibleCount] = useState(POLICIES_PAGE_SIZE);

  const filtered = useMemo(() => {
    const base =
      ownerFilter === "yours" ? myPolicies : [...myPolicies, ...otherPolicies];
    if (!searchValue) return base;
    const needle = searchValue.toLowerCase();
    return base.filter((r) =>
      (r.leaderboard.policy.name ?? "").toLowerCase().includes(needle),
    );
  }, [ownerFilter, myPolicies, otherPolicies, searchValue]);

  const visible = useMemo(
    () => filtered.slice(0, visibleCount),
    [filtered, visibleCount],
  );
  const hasMore = visible.length < filtered.length;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <input
          type="text"
          value={searchValue}
          onChange={(e) => {
            setSearchValue(e.target.value);
            setVisibleCount(POLICIES_PAGE_SIZE);
          }}
          placeholder="Search policies..."
          className="border-border bg-surface text-foreground placeholder:text-foreground-muted flex-1 rounded-lg border px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-blue-500"
        />
        <SegmentedControl
          options={[
            { value: "all", label: "All" },
            { value: "yours", label: "Yours" },
          ]}
          value={ownerFilter}
          onChange={(v) => {
            setOwnerFilter(v as "yours" | "all");
            setVisibleCount(POLICIES_PAGE_SIZE);
          }}
        />
        <SegmentedControl
          options={[
            { value: "latest", label: "Latest" },
            { value: "all_versions", label: "All versions" },
          ]}
          value={allVersions ? "all_versions" : "latest"}
          onChange={(v) =>
            updateParams({ all_versions: v === "all_versions" ? "true" : null })
          }
        />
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

      {hasMore && (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setVisibleCount((c) => c + POLICIES_PAGE_SIZE)}
            className="text-foreground-muted hover:text-foreground rounded-lg px-4 py-2 text-sm transition-colors hover:bg-blue-500/10"
          >
            Show more ({filtered.length - visible.length} remaining)
          </button>
        </div>
      )}
    </div>
  );
}
