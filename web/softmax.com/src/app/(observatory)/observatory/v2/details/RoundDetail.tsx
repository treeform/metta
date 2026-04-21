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
import type {
  V2EpisodeRequestRow,
  PoolDetailPublic,
  RoundDetailPublic,
} from "@observatory/lib/api";

import { BreadcrumbItem } from "../components/Breadcrumbs";
import { DetailHeader } from "../components/DetailHeader";
import { apiGet, formatDate, ICONS, SectionHeader, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";
import { PoolStandings } from "./PoolStandings";

type Phase = {
  label: string;
  summary?: string;
  pool_id: string;
  display: string;
};

export function RoundDetail({ roundId }: { roundId: string }) {
  const { data, setDetailView } = useV2Explorer();
  const [detail, setDetail] = useState<RoundDetailPublic | null>(null);
  const [poolDetails, setPoolDetails] = useState<
    Record<string, PoolDetailPublic>
  >({});
  const [poolEpisodes, setPoolEpisodes] = useState<
    Record<string, V2EpisodeRequestRow[]>
  >({});
  const [rdLoading, setRdLoading] = useState(true);

  useEffect(() => {
    setRdLoading(true);
    setPoolDetails({});
    setPoolEpisodes({});
    void apiGet<RoundDetailPublic>(`/v2/rounds/${roundId}`).then((d) => {
      setDetail(d);
      setRdLoading(false);
      for (const pool of d.pools) {
        void apiGet<PoolDetailPublic>(`/v2/pools/${pool.id}`).then((pd) => {
          setPoolDetails((prev) => ({ ...prev, [pool.id]: pd }));
        });
        void apiGet<V2EpisodeRequestRow[]>(
          `/v2/episode-requests?pool_id=${pool.id}`,
        ).then((eps) => {
          setPoolEpisodes((prev) => ({ ...prev, [pool.id]: eps }));
        });
      }
    });
  }, [roundId]);

  if (rdLoading)
    return (
      <div className="py-4 text-[12px] text-[var(--fg-muted)]">
        Loading round...
      </div>
    );
  if (!detail) return null;

  const rdPhases: Phase[] =
    (detail.round_display as { phases?: Phase[] } | null)?.phases ?? [];

  const displayPhases = detail.pools.map((pool, i) => {
    const rdPhase = rdPhases[i];
    return {
      label: rdPhase?.label ?? pool.label,
      summary: rdPhase?.summary ?? pool.pool_type,
      pool_id: pool.id,
      display: rdPhase?.display ?? "leaderboard",
    };
  });

  const league = data.leagues.find(
    (l) => l.name === detail.division.league.name,
  );
  const leagueCrumbs: BreadcrumbItem[] = league
    ? [
        {
          label: league.game.name,
          icon: ICONS.game,
          onClick: () => setDetailView({ type: "game", id: league.game.id }),
        },
        {
          label: detail.division.league.name,
          icon: ICONS.league,
          onClick: () => setDetailView({ type: "league", id: league.id }),
        },
      ]
    : [
        {
          label: detail.division.league.name,
          icon: ICONS.league,
        },
      ];

  return (
    <div>
      <DetailHeader
        breadcrumbs={[
          ...leagueCrumbs,
          {
            label: detail.division.name,
            icon: ICONS.division,
            onClick: () =>
              setDetailView({ type: "division", id: detail.division.id }),
          },
          { label: `Round #${detail.round_number}`, icon: ICONS.round },
        ]}
        title={`Round #${detail.round_number}`}
        subtitle={
          <>
            <StatusTag status={detail.status} />
            <span>{detail.execution_backend}</span>
            {detail.started_at && (
              <span>Started {formatDate(detail.started_at)}</span>
            )}
            {detail.completed_at && (
              <span>Completed {formatDate(detail.completed_at)}</span>
            )}
          </>
        }
      />
      {detail.error && (
        <div className="mb-4 rounded border border-[rgba(179,110,78,0.35)] bg-[rgba(179,110,78,0.1)] px-3 py-2 text-[12px] font-[var(--font-sans)] text-[var(--breaking)]">
          {detail.error}
        </div>
      )}

      {displayPhases.length > 1 && (
        <div className="mb-2 flex items-center gap-1 overflow-x-auto py-3">
          {displayPhases.map((phase, i) => (
            <div key={phase.pool_id} className="flex items-center gap-1">
              {i > 0 && (
                <span className="px-1 text-[10px] text-[var(--fg-muted)]">
                  →
                </span>
              )}
              <div className="min-w-[100px] rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-1.5 text-center">
                <div className="text-[11px] font-semibold">{phase.label}</div>
                {phase.summary && (
                  <div className="text-[10px] text-[var(--fg-muted)]">
                    {phase.summary}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-4">
        {displayPhases.map((phase, i) => {
          const poolDetail = poolDetails[phase.pool_id] ?? null;
          const poolRow = detail.pools.find((p) => p.id === phase.pool_id);

          const prevPoolDetail =
            i > 0 ? (poolDetails[displayPhases[i - 1].pool_id] ?? null) : null;
          const advancedCount = prevPoolDetail
            ? prevPoolDetail.entries.filter(
                (e) =>
                  !(e.metadata as Record<string, unknown> | null)?.eliminated,
              ).length
            : 0;

          return (
            <div key={phase.pool_id}>
              {i > 0 && displayPhases.length > 1 && (
                <div className="flex items-center justify-center py-2 text-[11px] text-[var(--fg-muted)]">
                  <div className="h-px flex-1 bg-[var(--border)]" />
                  <span className="px-3">
                    {advancedCount > 0
                      ? `${advancedCount} advanced`
                      : "next stage"}
                  </span>
                  <div className="h-px flex-1 bg-[var(--border)]" />
                </div>
              )}
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
                <div className="mb-3 flex items-center justify-between">
                  <button
                    type="button"
                    onClick={() =>
                      setDetailView({ type: "pool", id: phase.pool_id })
                    }
                    className="group text-left"
                  >
                    <h3 className="text-sm font-semibold group-hover:text-[var(--accent-strong)] group-hover:underline">
                      {displayPhases.length > 1 && (
                        <span className="mr-1 text-[var(--fg-muted)]">
                          Phase {i + 1}:
                        </span>
                      )}
                      {phase.label}
                    </h3>
                    {phase.summary && (
                      <div className="text-[11px] text-[var(--fg-muted)]">
                        {phase.summary}
                      </div>
                    )}
                  </button>
                  {poolRow && <StatusTag status={poolRow.status} />}
                </div>

                {poolDetail ? (
                  <PoolStandings
                    poolDetail={poolDetail}
                    episodes={poolEpisodes[phase.pool_id] ?? []}
                  />
                ) : (
                  <div className="py-2 text-[11px] text-[var(--fg-muted)]">
                    Loading pool data...
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {detail.results.length > 0 && (
        <div className="mt-6">
          <SectionHeader>Final Results</SectionHeader>
          <Table>
            <TableHeader>
              <TH>Rank</TH>
              <TH>Player</TH>
              <TH>Policy</TH>
              <TH>Score</TH>
            </TableHeader>
            <TableBody>
              {detail.results.map((r) => (
                <TR key={r.id}>
                  <TD className="font-bold">{r.rank}</TD>
                  <TD>
                    {r.player ? (
                      <button
                        type="button"
                        className="font-medium text-[var(--accent-strong)] hover:underline"
                        onClick={() =>
                          setDetailView({
                            type: "player",
                            id: r.player!.id,
                          })
                        }
                      >
                        {r.player.name}
                      </button>
                    ) : (
                      <span className="text-[var(--fg-muted)]">—</span>
                    )}
                  </TD>
                  <TD>{r.policy_version.label}</TD>
                  <TD>{r.score.toFixed(4)}</TD>
                </TR>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
