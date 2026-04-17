"use client";

import { useState } from "react";

import { MatchesTable } from "@observatory/components/MatchesTable";
import type { SeasonMatchSummary } from "@observatory/lib/api";

export function MatchHistoryFade({
  matches,
  visibleCount,
  hasMore,
}: {
  matches: SeasonMatchSummary[];
  visibleCount: number;
  hasMore: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const displayMatches = expanded ? matches : matches.slice(0, visibleCount);

  return (
    <div className="relative">
      <div className="overflow-x-auto">
        <MatchesTable matches={displayMatches} showTournament showPool />
      </div>
      {hasMore && !expanded && (
        <>
          <div
            className="pointer-events-none absolute right-0 bottom-0 left-0 h-16"
            style={{
              background:
                "linear-gradient(to bottom, transparent, var(--surface))",
            }}
          />
          <div className="mt-2 text-center">
            <button
              type="button"
              onClick={() => setExpanded(true)}
              className="text-foreground-muted hover:text-foreground cursor-pointer text-xs transition-colors"
            >
              View all {matches.length} matches
            </button>
          </div>
        </>
      )}
    </div>
  );
}
