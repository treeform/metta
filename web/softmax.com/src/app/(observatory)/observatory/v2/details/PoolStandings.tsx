"use client";

import { useMemo } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type {
  V2EpisodeRequestRow,
  PoolDetailPublic,
} from "@observatory/lib/api";

import { EpisodeCard } from "../components/EpisodeCard";
import { useV2Explorer } from "../V2ExplorerContext";

export function PoolStandings({
  poolDetail,
  episodes,
}: {
  poolDetail: PoolDetailPublic;
  episodes: V2EpisodeRequestRow[];
}) {
  const { setDetailView } = useV2Explorer();
  const sorted = useMemo(() => {
    return [...poolDetail.entries].sort((a, b) => {
      const aMeta = a.metadata as Record<string, unknown> | null;
      const bMeta = b.metadata as Record<string, unknown> | null;
      const aElim = aMeta?.eliminated === true ? 1 : 0;
      const bElim = bMeta?.eliminated === true ? 1 : 0;
      if (aElim !== bElim) return aElim - bElim;
      const aS = (aMeta?.avg_score as number) ?? 0;
      const bS = (bMeta?.avg_score as number) ?? 0;
      return bS - aS || a.seed_order - b.seed_order;
    });
  }, [poolDetail.entries]);

  if (sorted.length === 0) {
    return <div className="text-[11px] text-[var(--fg-muted)]">No entries</div>;
  }

  return (
    <>
      <div className="mb-1 text-[11px] font-medium text-[var(--fg-muted)]">
        Standings
      </div>
      <Table>
        <TableHeader>
          <TH>#</TH>
          <TH>Player</TH>
          <TH>Policy</TH>
          <TH>Score</TH>
        </TableHeader>
        <TableBody>
          {sorted.map((entry, rank) => {
            const meta = entry.metadata as Record<string, unknown> | null;
            const score = meta?.avg_score as number | undefined;
            const eliminated = meta?.eliminated === true;
            return (
              <TR key={entry.id} className={eliminated ? "opacity-40" : ""}>
                <TD className="font-bold">{rank + 1}</TD>
                <TD>
                  <span className={eliminated ? "line-through" : ""}>
                    {entry.player ? (
                      <button
                        type="button"
                        className="font-medium text-[var(--accent-strong)] hover:underline"
                        onClick={() =>
                          setDetailView({
                            type: "player",
                            id: entry.player!.id,
                          })
                        }
                      >
                        {entry.player.name}
                      </button>
                    ) : (
                      <span className="text-[var(--fg-muted)]">—</span>
                    )}
                  </span>
                </TD>
                <TD>
                  <span className={eliminated ? "line-through" : ""}>
                    {entry.policy_version.label}
                  </span>
                </TD>
                <TD>
                  {score != null ? score.toFixed(4) : "—"}
                  {eliminated && (
                    <span className="ml-2 rounded-full bg-[rgba(179,110,78,0.14)] px-2 py-0.5 text-[9px] font-[var(--font-sans)] font-semibold tracking-[0.08em] text-[var(--breaking)] uppercase">
                      Eliminated
                    </span>
                  )}
                </TD>
              </TR>
            );
          })}
        </TableBody>
      </Table>

      {episodes.length > 0 && (
        <div className="mt-4">
          <div className="mb-1 text-[11px] font-medium text-[var(--fg-muted)]">
            Episodes ({episodes.length})
          </div>
          <div className="space-y-2">
            {episodes.map((ep, epIdx) => (
              <EpisodeCard key={ep.id} ep={ep} index={epIdx} />
            ))}
          </div>
        </div>
      )}
    </>
  );
}
