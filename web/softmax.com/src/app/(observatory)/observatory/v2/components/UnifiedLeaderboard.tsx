"use client";

import clsx from "clsx";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type {
  DivisionPublic,
  LeaderboardEntryPublic,
} from "@observatory/lib/api";

import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { useMineIds } from "../hooks/useMineIds";
import { useV2Explorer } from "../V2ExplorerContext";

type MergedEntry = LeaderboardEntryPublic & {
  divisionId: string;
  divisionName: string;
  divisionLevel: number;
  globalRank: number;
};

type LeaderboardRow =
  | { type: "divider"; divisionId: string; divisionName: string; level: number }
  | { type: "entry"; entry: MergedEntry };

function DivisionLeaderboardData({
  division,
  onData,
}: {
  division: DivisionPublic;
  onData: (divisionId: string, entries: LeaderboardEntryPublic[]) => void;
}) {
  const lb = useDivisionLeaderboard(division.id);
  const onDataRef = useRef(onData);
  onDataRef.current = onData;

  useEffect(() => {
    if (lb.data) onDataRef.current(division.id, lb.data);
  }, [division.id, lb.data]);

  return null;
}

export function UnifiedLeaderboard({
  divisions,
  compact = false,
  maxRows,
  scrollToDivisionId,
  onPlayerClick,
}: {
  divisions: DivisionPublic[];
  compact?: boolean;
  maxRows?: number;
  scrollToDivisionId?: string | null;
  onPlayerClick?: (playerId: string) => void;
}) {
  const { setDetailView } = useV2Explorer();
  const mineIds = useMineIds();
  const containerRef = useRef<HTMLDivElement>(null);
  const dividerRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const dataRef = useRef<Record<string, LeaderboardEntryPublic[]>>({});
  const [updateKey, setUpdateKey] = useState(0);

  const handleData = useCallback(
    (divisionId: string, entries: LeaderboardEntryPublic[]) => {
      dataRef.current[divisionId] = entries;
      setUpdateKey((k) => k + 1);
    },
    [],
  );

  const sortedDivisions = useMemo(
    () => [...divisions].sort((a, b) => b.level - a.level),
    [divisions],
  );

  const rows = useMemo<LeaderboardRow[]>(() => {
    const result: LeaderboardRow[] = [];
    let globalRank = 1;
    for (const div of sortedDivisions) {
      const entries = dataRef.current[div.id] ?? [];
      if (sortedDivisions.length > 1) {
        result.push({
          type: "divider",
          divisionId: div.id,
          divisionName: div.name,
          level: div.level,
        });
      }
      const sorted = [...entries].sort((a, b) => b.avg_score - a.avg_score);
      for (const entry of sorted) {
        result.push({
          type: "entry",
          entry: {
            ...entry,
            divisionId: div.id,
            divisionName: div.name,
            divisionLevel: div.level,
            globalRank: globalRank++,
          },
        });
      }
    }
    return result;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sortedDivisions, updateKey]);

  const displayRows = maxRows
    ? rows.slice(0, maxRows + sortedDivisions.length)
    : rows;
  const entryCount = rows.filter((r) => r.type === "entry").length;

  useEffect(() => {
    if (!scrollToDivisionId) return;
    const el = dividerRefs.current[scrollToDivisionId];
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [scrollToDivisionId]);

  const handlePlayerClick = (playerId: string) => {
    if (onPlayerClick) onPlayerClick(playerId);
    else setDetailView({ type: "player", id: playerId });
  };

  return (
    <>
      {sortedDivisions.map((div) => (
        <DivisionLeaderboardData
          key={div.id}
          division={div}
          onData={handleData}
        />
      ))}
      <div
        ref={containerRef}
        className={clsx("overflow-y-auto", compact && "max-h-[320px]")}
      >
        {entryCount === 0 ? (
          <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
            No completed rounds yet. Standings appear after the first round
            completes.
          </div>
        ) : (
          <div>
            <div className="flex items-baseline gap-3.5 border-b border-[var(--fg)] pb-1 text-[11px] font-medium tracking-[0.05em] text-[var(--fg-muted)] uppercase">
              <span className="w-6 shrink-0 text-right">#</span>
              <span className="min-w-0 flex-1">Player</span>
              <span className="shrink-0 tabular-nums">Score</span>
            </div>
            {displayRows.map((row, i) => {
              if (row.type === "divider") {
                return (
                  <div
                    key={`div-${row.divisionId}`}
                    ref={(el) => {
                      dividerRefs.current[row.divisionId] = el;
                    }}
                    className="eyebrow mt-3 flex items-center gap-2 border-b border-[var(--border)] pb-1 text-[10px] text-[var(--fg-muted)]"
                  >
                    <span>{row.divisionName}</span>
                    <span className="font-mono">L{row.level}</span>
                  </div>
                );
              }
              const e = row.entry;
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
                    {e.globalRank}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      e.player_id && handlePlayerClick(e.player_id)
                    }
                    className="min-w-0 flex-1 truncate text-left font-[var(--font-serif)] text-[var(--fg)] hover:underline"
                  >
                    {e.player_name ?? e.player_id?.slice(0, 8) ?? "—"}
                  </button>
                  <span className="shrink-0 text-[var(--fg)] tabular-nums">
                    {e.avg_score.toFixed(2)}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </>
  );
}
