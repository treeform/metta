"use client";

import clsx from "clsx";
import { useEffect, useMemo, useState } from "react";

import type {
  PoolDetailPublic,
  PolicyPoolPublic,
  RoundDetailPublic,
  RoundResultPublic,
  V2EpisodeRequestRow,
} from "@observatory/lib/api";

import { DetailHeader } from "../components/DetailHeader";
import { EpisodeCard } from "../components/EpisodeCard";
import { Chip, StatusDot, toneForStatus } from "../components/primitives";
import { apiGet, formatDate, ICONS } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type RankedResult = RoundResultPublic & {
  __mine: boolean;
};

export function RoundDetail({ roundId }: { roundId: string }) {
  const { data, myOverview, setActiveTab, setDetailView } = useV2Explorer();
  const [detail, setDetail] = useState<RoundDetailPublic | null>(null);
  const [poolDetails, setPoolDetails] = useState<
    Record<string, PoolDetailPublic>
  >({});
  const [poolEpisodes, setPoolEpisodes] = useState<
    Record<string, V2EpisodeRequestRow[]>
  >({});
  const [loading, setLoading] = useState(true);
  const [selectedPoolId, setSelectedPoolId] = useState<string | null>(null);

  const mineIds = useMemo(() => {
    const s = new Set<string>();
    for (const p of myOverview.data?.players ?? []) s.add(p.id);
    return s;
  }, [myOverview.data?.players]);

  useEffect(() => {
    setLoading(true);
    setPoolDetails({});
    setPoolEpisodes({});
    setSelectedPoolId(null);
    void apiGet<RoundDetailPublic>(`/v2/rounds/${roundId}`).then((d) => {
      setDetail(d);
      setLoading(false);
      if (d.pools[0]) setSelectedPoolId(d.pools[0].id);
      for (const pool of d.pools) {
        void apiGet<PoolDetailPublic>(`/v2/pools/${pool.id}`).then((pd) => {
          setPoolDetails((prev) => ({ ...prev, [pool.id]: pd }));
        });
        void apiGet<V2EpisodeRequestRow[]>(
          `/v2/episode-requests?pool_id=${pool.id}&limit=1000`,
        ).then((eps) => {
          setPoolEpisodes((prev) => ({ ...prev, [pool.id]: eps }));
        });
      }
    });
  }, [roundId]);

  if (loading) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        Loading round...
      </div>
    );
  }
  if (!detail) return null;

  const ranked: RankedResult[] = detail.results
    .slice()
    .sort((a, b) => a.rank - b.rank)
    .map((r) => ({
      ...r,
      __mine: !!r.player && mineIds.has(r.player.id),
    }));

  const myResults = ranked.filter((r) => r.__mine);

  const firstPoolEntryCount = detail.pools[0]
    ? (poolDetails[detail.pools[0].id]?.entries.length ?? 0)
    : 0;
  const totalEntrants = ranked.length || firstPoolEntryCount;
  const totalEpisodes = detail.pools.reduce(
    (acc, p) => acc + (poolEpisodes[p.id]?.length ?? 0),
    0,
  );

  const league = data.leagues.find(
    (l) => l.name === detail.division.league.name,
  );

  const selectedPool =
    detail.pools.find((p) => p.id === selectedPoolId) ?? null;
  const rdPhases =
    (detail.round_display as { phases?: { label?: string }[] } | null)
      ?.phases ?? [];

  const subtitleParts: string[] = [detail.status];
  if (totalEntrants > 0)
    subtitleParts.push(
      `${totalEntrants} entrant${totalEntrants !== 1 ? "s" : ""}`,
    );
  if (totalEpisodes > 0)
    subtitleParts.push(
      `${totalEpisodes} episode${totalEpisodes !== 1 ? "s" : ""}`,
    );
  if (detail.started_at)
    subtitleParts.push(`started ${formatDate(detail.started_at)}`);

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: detail.division.league.name,
            icon: ICONS.league,
            onClick: league
              ? () => setDetailView({ type: "league", id: league.id })
              : undefined,
          },
          {
            label: detail.division.name,
            icon: ICONS.division,
            onClick: () =>
              setDetailView({ type: "division", id: detail.division.id }),
          },
          { label: `Round #${detail.round_number}`, icon: ICONS.round },
        ]}
        title={`Round #${detail.round_number}`}
        subtitle={subtitleParts.join(" · ")}
        right={
          <Chip tone={toneForStatus(detail.status)}>
            <StatusDot status={detail.status} /> {detail.status}
          </Chip>
        }
      />

      {detail.error && (
        <div className="border-b border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
          {detail.error}
        </div>
      )}

      {myResults.length > 0 && <MyPerformance results={myResults} />}

      <OverallStandings ranked={ranked} />

      <section>
        <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
            Stages
          </h2>
          <span className="text-[11.5px] text-[var(--fg-muted)]">
            {detail.pools.length} stage{detail.pools.length !== 1 ? "s" : ""}
          </span>
        </div>

        {detail.pools.length > 1 && (
          <div className="mb-4 flex gap-1 border-b border-[var(--border)] text-[12px]">
            {detail.pools.map((pool, i) => {
              const phaseLabel = rdPhases[i]?.label ?? pool.label;
              const episodeCount = poolEpisodes[pool.id]?.length ?? 0;
              return (
                <button
                  key={pool.id}
                  type="button"
                  onClick={() => setSelectedPoolId(pool.id)}
                  className={clsx(
                    "px-3 py-1.5 font-semibold tracking-[0.04em] transition-colors",
                    pool.id === selectedPoolId
                      ? "border-b-2 border-[var(--ink)] text-[var(--ink)]"
                      : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
                  )}
                >
                  {phaseLabel}{" "}
                  <span className="font-normal text-[var(--fg-muted)]">
                    ({episodeCount})
                  </span>
                </button>
              );
            })}
          </div>
        )}

        <EpisodesPanel
          pool={selectedPool}
          episodes={
            selectedPool ? (poolEpisodes[selectedPool.id] ?? null) : null
          }
        />
      </section>
    </div>
  );
}

function MyPerformance({ results }: { results: RankedResult[] }) {
  return (
    <section>
      <div className="mb-3">
        <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
          Your Performance
        </h2>
      </div>
      <div className="border-b border-[var(--border)] pb-4">
        {results.map((r) => (
          <div
            key={r.id}
            className="row-mine flex items-baseline gap-3.5 rounded-sm px-2 py-[6px] text-[14px]"
          >
            <span className="w-6 shrink-0 text-right text-[13px] text-[var(--fg-muted)] tabular-nums">
              #{r.rank}
            </span>
            <span className="min-w-0 flex-1 truncate font-[var(--font-serif)] text-[var(--fg)]">
              {r.player?.name ?? "—"}
            </span>
            <span
              className="shrink-0 text-[11.5px] text-[var(--fg-muted)]"
              style={{ fontFamily: "var(--font-mono)" }}
            >
              {r.policy_version.label}
            </span>
            <span className="shrink-0 font-semibold text-[var(--fg)] tabular-nums">
              {r.score.toFixed(4)}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

function OverallStandings({ ranked }: { ranked: RankedResult[] }) {
  const { setDetailView } = useV2Explorer();

  return (
    <section>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
          Standings
        </h2>
        {ranked.length > 0 && (
          <span className="text-[11.5px] text-[var(--fg-muted)]">
            {ranked.length} entrant{ranked.length !== 1 ? "s" : ""}
          </span>
        )}
      </div>

      {ranked.length === 0 ? (
        <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No results yet.
        </div>
      ) : (
        <div>
          <div className="flex items-baseline gap-3.5 border-b border-[var(--fg)] pb-1 text-[11px] font-medium tracking-[0.05em] text-[var(--fg-muted)] uppercase">
            <span className="w-6 shrink-0 text-right">#</span>
            <span className="min-w-0 flex-1">Player</span>
            <span className="w-32 shrink-0 text-right">Policy</span>
            <span className="w-20 shrink-0 text-right tabular-nums">Score</span>
          </div>
          {ranked.map((r) => (
            <div
              key={r.id}
              className={clsx(
                "flex items-baseline gap-3.5 border-b border-[rgba(0,0,0,0.06)] py-[5px] text-[14px]",
                r.__mine && "row-mine rounded-sm px-2",
              )}
            >
              <span className="w-6 shrink-0 text-right text-[13px] text-[var(--fg-muted)] tabular-nums">
                {r.rank}
              </span>
              <span className="min-w-0 flex-1 truncate">
                {r.player ? (
                  <button
                    type="button"
                    onClick={() =>
                      setDetailView({ type: "player", id: r.player!.id })
                    }
                    className="font-[var(--font-serif)] text-[var(--fg)] hover:underline"
                  >
                    {r.player.name}
                  </button>
                ) : (
                  <span className="text-[var(--fg-muted)]">—</span>
                )}
                {r.__mine && (
                  <span className="ml-2 text-[10px] font-semibold tracking-[0.08em] text-[var(--accent-strong)] uppercase">
                    You
                  </span>
                )}
              </span>
              <span
                className="w-32 shrink-0 truncate text-right text-[11.5px] text-[var(--fg-muted)]"
                style={{ fontFamily: "var(--font-mono)" }}
              >
                {r.policy_version.label}
              </span>
              <span className="w-20 shrink-0 text-right font-semibold text-[var(--fg)] tabular-nums">
                {r.score.toFixed(4)}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function EpisodesPanel({
  pool,
  episodes,
}: {
  pool: PolicyPoolPublic | null;
  episodes: V2EpisodeRequestRow[] | null;
}) {
  if (pool == null) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        Select a stage to view its episodes.
      </div>
    );
  }
  if (episodes == null) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        Loading episodes...
      </div>
    );
  }
  if (episodes.length === 0) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        No episodes in this stage yet.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {episodes.map((ep, i) => (
        <EpisodeCard key={ep.id} ep={ep} index={i} />
      ))}
    </div>
  );
}
