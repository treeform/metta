"use client";

import clsx from "clsx";

import type { LeaderboardEntryPublic } from "@observatory/lib/api";

import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { useMineIds } from "../hooks/useMineIds";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionLeaderboard({
  divisionId,
  maxRows,
}: {
  divisionId: string;
  maxRows?: number;
}) {
  const { setDetailView } = useV2Explorer();
  const mineIds = useMineIds();
  const { data: entries, loading } = useDivisionLeaderboard(divisionId);

  if (loading) {
    return (
      <div className="py-4 text-[12px] text-[var(--fg-muted)] italic">
        Loading leaderboard...
      </div>
    );
  }

  const sorted = [...(entries ?? [])].sort((a, b) => b.avg_score - a.avg_score);
  const display = maxRows ? sorted.slice(0, maxRows) : sorted;

  if (display.length === 0) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        No completed rounds yet. Standings appear after the first round
        completes.
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-baseline gap-3.5 border-b border-[var(--fg)] pb-1 text-[11px] font-medium tracking-[0.05em] text-[var(--fg-muted)] uppercase">
        <span className="w-6 shrink-0 text-right">#</span>
        <span className="min-w-0 flex-1">Player</span>
        <span className="w-16 shrink-0 text-right tabular-nums">Score</span>
        <span className="w-12 shrink-0 text-right tabular-nums">Rounds</span>
      </div>
      {display.map((e: LeaderboardEntryPublic, i: number) => {
        const isMine = !!e.player_id && mineIds.has(e.player_id);
        return (
          <div
            key={e.player_id ?? `row-${i}`}
            className={clsx(
              "flex items-baseline gap-3.5 border-b border-[rgba(0,0,0,0.06)] py-[5px] text-[14px]",
              isMine && "row-mine rounded-sm px-1",
            )}
          >
            <span className="w-6 shrink-0 text-right text-[13px] text-[var(--fg-muted)] tabular-nums">
              {i + 1}
            </span>
            {e.player_id && e.player_name ? (
              <button
                type="button"
                onClick={() =>
                  setDetailView({ type: "player", id: e.player_id! })
                }
                className="min-w-0 flex-1 truncate text-left font-[var(--font-serif)] text-[var(--fg)] hover:underline"
              >
                {e.player_name}
              </button>
            ) : (
              <span className="min-w-0 flex-1 truncate font-[var(--font-serif)] text-[var(--fg-muted)]">
                {e.player_id?.slice(0, 8) ?? "—"}
              </span>
            )}
            <span className="w-16 shrink-0 text-right text-[var(--fg)] tabular-nums">
              {e.avg_score.toFixed(2)}
            </span>
            <span className="w-12 shrink-0 text-right text-[12px] text-[var(--fg-muted)] tabular-nums">
              {e.rounds_played}
            </span>
          </div>
        );
      })}
    </div>
  );
}
