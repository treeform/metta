"use client";

import clsx from "clsx";

import type { LeaderboardEntryPublic } from "@observatory/lib/api";

import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { useMineIds } from "../hooks/useMineIds";
import { useV2Explorer } from "../V2ExplorerContext";
import { SkeletonRows } from "./primitives";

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
    return <SkeletonRows count={5} />;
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
      <div className="flex items-baseline gap-3.5 border-b border-[var(--border-strong)] pb-1 text-[11px] font-medium tracking-[0.05em] text-[var(--fg-muted)] uppercase">
        <span className="w-6 shrink-0 text-right">#</span>
        <span className="min-w-0 flex-1">Player</span>
        <span className="w-16 shrink-0 text-right tabular-nums">Score</span>
        <span className="w-12 shrink-0 text-right tabular-nums">Rounds</span>
      </div>
      {display.map((e: LeaderboardEntryPublic, i: number) => {
        const isMine = !!e.player_id && mineIds.has(e.player_id);
        const rank = i + 1;
        const medalColor =
          rank === 1
            ? "var(--ink-gold)"
            : rank === 2
              ? "var(--fg-subtle)"
              : rank === 3
                ? "var(--ink-terracotta)"
                : undefined;
        return (
          <div
            key={e.player_id ?? `row-${i}`}
            role="button"
            tabIndex={0}
            onClick={(ev) => {
              if ((ev.target as HTMLElement).closest("a, button")) return;
              if (e.player_id)
                setDetailView({ type: "player", id: e.player_id });
            }}
            onKeyDown={(ev) => {
              if (ev.key === "Enter" || ev.key === " ") {
                ev.preventDefault();
                if (e.player_id)
                  setDetailView({ type: "player", id: e.player_id });
              }
            }}
            className={clsx(
              "group/row flex cursor-pointer items-baseline gap-3.5 border-b border-[rgba(0,0,0,0.06)] py-[5px] text-[14px] transition-colors hover:bg-[var(--surface-alt)]",
              isMine && "row-mine",
            )}
            style={{
              opacity: isMine
                ? 0.9
                : rank <= 10
                  ? 0.9
                  : Math.max(0.5, 0.9 - (rank - 10) * 0.04),
            }}
          >
            <span
              className="w-6 shrink-0 text-right text-[13px] tabular-nums"
              style={{
                color: medalColor ?? "var(--fg-muted)",
                fontWeight: medalColor ? 700 : undefined,
              }}
            >
              {rank}
            </span>
            {e.player_id && e.player_name ? (
              <span className="min-w-0 flex-1 truncate text-left">
                <button
                  type="button"
                  onClick={() =>
                    setDetailView({ type: "player", id: e.player_id! })
                  }
                  className="mine-name font-[var(--font-serif)] hover:underline"
                  style={{ color: medalColor ?? "var(--fg)" }}
                >
                  {e.player_name}
                </button>
              </span>
            ) : (
              <span className="min-w-0 flex-1 truncate font-[var(--font-serif)] text-[var(--fg-muted)]">
                {e.player_id?.slice(0, 8) ?? "—"}
              </span>
            )}
            <span
              className="w-16 shrink-0 text-right tabular-nums"
              style={{ color: medalColor ?? "var(--fg)" }}
            >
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
