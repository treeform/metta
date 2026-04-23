"use client";

import { useEffect, useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { LeaderboardEntryPublic } from "@observatory/lib/api";

import { apiGet, SectionHeader } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionLeaderboard({ divisionId }: { divisionId: string }) {
  const { setDetailView } = useV2Explorer();
  const [entries, setEntries] = useState<LeaderboardEntryPublic[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    void apiGet<LeaderboardEntryPublic[]>(
      `/v2/divisions/${divisionId}/leaderboard`,
    ).then((data) => {
      setEntries(data);
      setLoading(false);
    });
  }, [divisionId]);

  if (loading)
    return (
      <div className="py-2 text-[11px] text-[var(--fg-muted)]">
        Loading leaderboard...
      </div>
    );
  if (entries.length === 0) return null;

  return (
    <div>
      <SectionHeader>Leaderboard</SectionHeader>
      <Table>
        <TableHeader>
          <TH>#</TH>
          <TH>Player</TH>
          <TH>Policy</TH>
          <TH>Avg Score</TH>
          <TH>Rounds</TH>
          <TH>Best Rank</TH>
        </TableHeader>
        <TableBody>
          {entries.map((e, i) => (
            <TR key={e.policy_version_id ?? e.player_id ?? `row-${i}`}>
              <TD className="font-bold">{i + 1}</TD>
              <TD className="font-medium">
                {e.player_id && e.player_name ? (
                  <button
                    type="button"
                    className="text-[var(--accent-strong)] hover:underline"
                    onClick={() =>
                      setDetailView({ type: "player", id: e.player_id! })
                    }
                  >
                    {e.player_name}
                  </button>
                ) : (
                  <span className="text-[var(--fg-muted)]">—</span>
                )}
              </TD>
              <TD>{e.policy_label ?? "—"}</TD>
              <TD>{e.avg_score.toFixed(4)}</TD>
              <TD>{e.rounds_played}</TD>
              <TD>{e.best_rank}</TD>
            </TR>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
