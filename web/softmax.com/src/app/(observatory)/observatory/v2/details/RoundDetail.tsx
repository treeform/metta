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

import { EpisodeCard } from "../components/EpisodeCard";
import {
  Chip,
  Eyebrow,
  ScoreBar,
  StatusDot,
  toneForStatus,
} from "../components/primitives";
import { apiGet, formatDate } from "../shared";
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
      <div className="card px-4 py-3 text-sm text-[var(--text-muted)]">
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

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2 text-[11.5px] text-[var(--fg-muted)]">
        <button
          type="button"
          onClick={() => {
            setActiveTab("rounds");
            setDetailView(null);
          }}
          className="hover:text-[var(--ink)]"
        >
          Rounds
        </button>
        <span>›</span>
        {league ? (
          <button
            type="button"
            onClick={() => {
              setActiveTab("leagues");
              setDetailView({ type: "league", id: league.id });
            }}
            className="hover:text-[var(--ink)]"
          >
            {detail.division.league.name}
          </button>
        ) : (
          <span>{detail.division.league.name}</span>
        )}
        <span>›</span>
        <button
          type="button"
          onClick={() => {
            setActiveTab("leagues");
            setDetailView({ type: "division", id: detail.division.id });
          }}
          className="hover:text-[var(--ink)]"
        >
          {detail.division.name}
        </button>
        <span>›</span>
        <span className="font-semibold text-[var(--ink)]">
          Round #{detail.round_number}
        </span>
      </div>

      <section className="card overflow-hidden">
        <div className="grid grid-cols-12 gap-6 p-6">
          <div className="col-span-7">
            <div className="flex items-center gap-3">
              <Eyebrow>
                {detail.division.league.name} · {detail.division.name}
              </Eyebrow>
              <Chip tone={toneForStatus(detail.status)}>
                <StatusDot status={detail.status} /> {detail.status}
              </Chip>
            </div>
            <h1 className="mt-2 text-[44px] leading-none text-[var(--ink)]">
              Round #{detail.round_number}
            </h1>
            <p className="mt-2 max-w-[620px] text-[13.5px] text-[var(--text-muted)] italic">
              {detail.started_at ? (
                <>Started {formatDate(detail.started_at)}.</>
              ) : null}{" "}
              {detail.completed_at ? (
                <>Completed {formatDate(detail.completed_at)}.</>
              ) : null}
            </p>
          </div>
          <div className="col-span-5 grid grid-cols-2 gap-5 border-l border-[var(--border)] pl-6">
            <Stat label="Entrants" value={totalEntrants} />
            <Stat label="Episodes" value={totalEpisodes} />
          </div>
        </div>
      </section>

      {detail.error ? (
        <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
          {detail.error}
        </div>
      ) : null}

      <OverallStandings ranked={ranked} />

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-5">
          <Stages
            detail={detail}
            poolEpisodes={poolEpisodes}
            selectedPoolId={selectedPoolId}
            onSelect={setSelectedPoolId}
          />
        </div>
        <div className="col-span-7">
          <EpisodesPanel
            pool={selectedPool}
            episodes={
              selectedPool ? (poolEpisodes[selectedPool.id] ?? null) : null
            }
          />
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <Eyebrow>{label}</Eyebrow>
      <div className="num mt-1 text-[28px] leading-none text-[var(--ink)]">
        {value}
      </div>
    </div>
  );
}

function OverallStandings({ ranked }: { ranked: RankedResult[] }) {
  const { setDetailView } = useV2Explorer();
  const maxScore = Math.max(0, ...ranked.map((r) => r.score));

  return (
    <section>
      <div className="mb-3">
        <Eyebrow>
          Round standings
          {ranked.length > 0 ? ` · ${ranked.length} entrants` : ""}
        </Eyebrow>
      </div>
      <div className="card overflow-hidden">
        <div
          className="eyebrow grid gap-3 border-b border-[var(--border)] bg-[var(--surface-alt)] px-5 py-2.5 text-[10.5px] text-[var(--fg-muted)]"
          style={{ gridTemplateColumns: "2fr 2.5fr 1.5fr" }}
        >
          <div>Player</div>
          <div>Policy</div>
          <div className="text-right">Score</div>
        </div>
        {ranked.length === 0 ? (
          <div className="px-5 py-6 text-center text-[13px] text-[var(--text-muted)] italic">
            No results yet.
          </div>
        ) : (
          ranked.map((r) => (
            <div
              key={r.id}
              className={clsx(
                "grid items-center gap-3 border-b border-[var(--border)] px-5 py-3 last:border-0",
                r.__mine ? "row-mine" : "row",
              )}
              style={{ gridTemplateColumns: "2fr 2.5fr 1.5fr" }}
            >
              <div>
                <div className="flex items-center gap-2">
                  {r.player ? (
                    <button
                      type="button"
                      onClick={() =>
                        setDetailView({ type: "player", id: r.player!.id })
                      }
                      className="text-[14px] font-semibold text-[var(--ink)] hover:underline"
                    >
                      {r.player.name}
                    </button>
                  ) : (
                    <span className="text-[var(--fg-muted)]">—</span>
                  )}
                  {r.__mine ? <Chip tone="info">Your player</Chip> : null}
                </div>
              </div>
              <div
                className="truncate text-[11.5px]"
                style={{ fontFamily: "var(--font-mono)" }}
              >
                <a
                  href={`/observatory/policies/versions/${r.policy_version.id}`}
                  className="text-[var(--accent-strong)] hover:underline"
                >
                  {r.policy_version.label}
                </a>
              </div>
              <div>
                <div className="flex items-center justify-end gap-3">
                  <div className="max-w-[120px] flex-1">
                    <ScoreBar value={r.score} max={maxScore} />
                  </div>
                  <span className="num w-[64px] text-right text-[14px] font-semibold text-[var(--ink)]">
                    {r.score.toFixed(4)}
                  </span>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}

function Stages({
  detail,
  poolEpisodes,
  selectedPoolId,
  onSelect,
}: {
  detail: RoundDetailPublic;
  poolEpisodes: Record<string, V2EpisodeRequestRow[]>;
  selectedPoolId: string | null;
  onSelect: (poolId: string) => void;
}) {
  const rdPhases =
    (detail.round_display as { phases?: { label?: string }[] } | null)
      ?.phases ?? [];

  return (
    <section>
      <div className="mb-3">
        <Eyebrow>Stages</Eyebrow>
      </div>
      <div className="card divide-y divide-[var(--border)]">
        {detail.pools.map((pool, i) => {
          const active = pool.id === selectedPoolId;
          const phaseLabel = rdPhases[i]?.label ?? pool.label;
          const episodeCount = poolEpisodes[pool.id]?.length ?? 0;
          return (
            <button
              key={pool.id}
              type="button"
              onClick={() => onSelect(pool.id)}
              className={clsx(
                "flex w-full items-center gap-3 px-4 py-3 text-left transition-colors",
                active ? "bg-[var(--surface-alt)]" : "row",
              )}
            >
              <div
                className={clsx(
                  "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold",
                  active
                    ? "bg-[var(--ink)] text-[var(--cta-foreground)]"
                    : "bg-[var(--surface-alt)] text-[var(--fg-muted)]",
                )}
              >
                {i + 1}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="text-[14px] font-semibold text-[var(--ink)]">
                    {phaseLabel}
                  </span>
                  <Chip tone={toneForStatus(pool.status)}>
                    <StatusDot status={pool.status} /> {pool.status}
                  </Chip>
                </div>
                <div className="mt-0.5 text-[11px] text-[var(--fg-muted)]">
                  {pool.pool_type} · {episodeCount} episode
                  {episodeCount === 1 ? "" : "s"}
                </div>
              </div>
            </button>
          );
        })}
      </div>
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
  return (
    <section>
      <div className="mb-3">
        <Eyebrow>{pool ? `Episodes · ${pool.label}` : "Episodes"}</Eyebrow>
      </div>
      {pool == null ? (
        <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          Select a stage to view its episodes.
        </div>
      ) : episodes == null ? (
        <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)]">
          Loading episodes…
        </div>
      ) : episodes.length === 0 ? (
        <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No episodes in this stage yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3">
          {episodes.map((ep, i) => (
            <EpisodeCard key={ep.id} ep={ep} index={i} />
          ))}
        </div>
      )}
    </section>
  );
}
