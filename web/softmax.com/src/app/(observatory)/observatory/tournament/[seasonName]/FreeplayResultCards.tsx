"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useRef, useState } from "react";

import { PercentileSparkChart } from "@observatory/components/PercentileSparkChart";
import type { FreeplayResultEntry } from "@observatory/lib/api";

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
  const totalBudget = lb.matches + fp.matches_remaining;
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
      className={`border-border bg-surface flex w-full cursor-pointer flex-col gap-3 rounded-lg border p-4 text-left shadow-sm transition-all ${selected ? "ring-2 ring-blue-500" : "hover:border-blue-400/50"}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-medium text-blue-500">
          {lb.policy.name}:v{lb.policy.version}
        </span>
        {isInEntryPool ? (
          <span className="shrink-0 rounded-full bg-yellow-100 px-2 py-0.5 text-xs font-medium text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400">
            Qualifying ({lb.matches}/{totalBudget})
          </span>
        ) : fp.matches_remaining > 0 ? (
          <span className="shrink-0 rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-800 dark:bg-blue-900/30 dark:text-blue-400">
            Competing ({lb.matches}/{totalBudget})
          </span>
        ) : (
          <span className="shrink-0 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800 dark:bg-green-900/30 dark:text-green-400">
            Qualified
          </span>
        )}
      </div>

      <div className="flex items-baseline gap-2">
        {lb.matches > 0 ? (
          <>
            <span className="font-mono text-lg">{lb.score.toPrecision(4)}</span>
            {lb.score_stddev != null && (
              <span className="text-foreground-muted font-mono text-xs">
                +/- {lb.score_stddev.toPrecision(3)}
              </span>
            )}
          </>
        ) : (
          <span className="text-foreground-muted text-sm">
            Waiting for matches...
          </span>
        )}
      </div>

      {percentileValues.length > 0 && (
        <PercentileSparkChart
          percentiles={percentiles}
          poolMin={poolMin}
          poolMax={poolMax}
        />
      )}

      <div className="text-foreground-muted text-xs">
        <span>
          {lb.matches} / {totalBudget} matches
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
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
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

export function FreeplayResultCards({
  seasonName,
  myPolicies,
  otherPolicies,
  initialSearch,
}: {
  seasonName: string;
  myPolicies: FreeplayResultEntry[];
  otherPolicies: FreeplayResultEntry[];
  initialSearch: string;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [searchValue, setSearchValue] = useState(initialSearch);
  const debounceRef = useRef<ReturnType<typeof setTimeout>>(undefined);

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

  const handleSearchChange = (value: string) => {
    setSearchValue(value);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(
      () => updateParams({ search: value || null }),
      300,
    );
  };

  const handleSelect = (id: string) => {
    updateParams({
      policy_version_ids: selectedId === id ? null : id,
    });
  };

  const allEntries = [...myPolicies, ...otherPolicies];
  const isEmpty = allEntries.length === 0;

  return (
    <div className="space-y-6">
      <input
        type="text"
        value={searchValue}
        onChange={(e) => handleSearchChange(e.target.value)}
        placeholder="Search policies..."
        className="border-border bg-surface text-foreground placeholder:text-foreground-muted w-full rounded-lg border px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-blue-500"
      />

      {isEmpty && (
        <div className="text-foreground-muted py-8 text-center text-sm">
          {searchValue
            ? "No policies match your search."
            : "No policies have completed matches yet."}
        </div>
      )}

      {myPolicies.length > 0 && (
        <section>
          <h3 className="text-foreground mb-3 text-sm font-medium">
            Your Policies
          </h3>
          <CardGrid
            entries={myPolicies}
            selectedId={selectedId}
            onSelect={handleSelect}
          />
        </section>
      )}

      {otherPolicies.length > 0 && (
        <section>
          {myPolicies.length > 0 && (
            <h3 className="text-foreground mb-3 text-sm font-medium">
              All Policies
            </h3>
          )}
          <CardGrid
            entries={otherPolicies}
            selectedId={selectedId}
            onSelect={handleSelect}
          />
        </section>
      )}
    </div>
  );
}
