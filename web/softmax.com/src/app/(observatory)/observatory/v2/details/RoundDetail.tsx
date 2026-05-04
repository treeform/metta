"use client";

import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";

import type {
  PoolDetailPublic,
  PolicyPoolPublic,
  RoundDetailPublic,
  RoundResultPublic,
  V2EpisodeRequestRow,
} from "@observatory/lib/api";

import { DetailHeader } from "../components/DetailHeader";
import { EpisodeCard } from "../components/EpisodeCard";
import {
  Chip,
  Skeleton,
  SkeletonRows,
  StatusDot,
  toneForStatus,
} from "../components/primitives";
import { useMineIds } from "../hooks/useMineIds";
import { apiGet, formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type RankedResult = RoundResultPublic & {
  __mine: boolean;
};

export function RoundDetail({ roundId }: { roundId: string }) {
  const { data, setActiveTab, setDetailView } = useV2Explorer();
  const mineIds = useMineIds();
  const [detail, setDetail] = useState<RoundDetailPublic | null>(null);
  const [poolDetails, setPoolDetails] = useState<
    Record<string, PoolDetailPublic>
  >({});
  const [poolEpisodes, setPoolEpisodes] = useState<
    Record<string, V2EpisodeRequestRow[]>
  >({});
  const [loading, setLoading] = useState(true);
  const [selectedPoolId, setSelectedPoolId] = useState<string | null>(null);
  const pendingEpNav = useRef<{ poolId: string; epIdx: number } | null>(null);
  const [epNavTrigger, setEpNavTrigger] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setPoolDetails({});
    setPoolEpisodes({});
    setSelectedPoolId(null);
    void apiGet<RoundDetailPublic>(`/v2/rounds/${roundId}`).then((d) => {
      if (cancelled) return;
      setDetail(d);
      setLoading(false);
      if (d.pools.length > 0) setSelectedPoolId(d.pools[d.pools.length - 1].id);
      for (const pool of d.pools) {
        void apiGet<PoolDetailPublic>(`/v2/pools/${pool.id}`).then((pd) => {
          if (cancelled) return;
          setPoolDetails((prev) => ({ ...prev, [pool.id]: pd }));
        });
        void apiGet<V2EpisodeRequestRow[]>(
          `/v2/episode-requests?pool_id=${pool.id}&limit=1000`,
        ).then((eps) => {
          if (cancelled) return;
          setPoolEpisodes((prev) => ({ ...prev, [pool.id]: eps }));
        });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [roundId]);

  if (loading) {
    return (
      <div className="space-y-6">
        <div>
          <Skeleton w={180} h={12} />
          <Skeleton w={260} h={32} className="mt-4" />
          <Skeleton w={320} h={13} className="mt-2" />
        </div>
        <div className="grid grid-cols-1 gap-12 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <SkeletonRows count={8} />
          <SkeletonRows count={6} />
        </div>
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

  const league = data.leagues.find((l) => l.id === detail.division.league.id);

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
            label: "Leagues",
            onClick: () => {
              setDetailView(null);
              setActiveTab("leagues");
            },
          },
          {
            label: league?.game.name ?? detail.division.league.name,
            onClick: league
              ? () => setDetailView({ type: "game", id: league.game.id })
              : undefined,
          },
          {
            label: detail.division.league.name,
            onClick: league
              ? () => setDetailView({ type: "league", id: league.id })
              : undefined,
          },
          {
            label: detail.division.name,
            onClick: () =>
              setDetailView({ type: "division", id: detail.division.id }),
          },
          { label: `Round #${detail.round_number}` },
        ]}
        title={
          <>
            {`Round #${detail.round_number}`}
            <span className="ml-3 inline-flex translate-y-[-2px] align-middle">
              <Chip tone={toneForStatus(detail.status)}>
                <StatusDot status={detail.status} /> {detail.status}
              </Chip>
            </span>
          </>
        }
        subtitle={subtitleParts.slice(1).join(" · ")}
      />

      {detail.error && (
        <div className="border-b border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
          {detail.error}
        </div>
      )}

      {myResults.length > 0 && (
        <MyPerformanceTimeline
          results={myResults}
          pools={detail.pools}
          poolEpisodes={poolEpisodes}
          mineIds={mineIds}
          rdPhases={rdPhases}
          onNavigateEpisode={(poolId, epIdx) => {
            pendingEpNav.current = { poolId, epIdx };
            setSelectedPoolId(poolId);
            setEpNavTrigger((n) => n + 1);
          }}
        />
      )}

      <div className="grid grid-cols-1 gap-12 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <OverallStandings ranked={ranked} />

        <div>
          <EpisodesPanel
            pools={detail.pools}
            poolDetails={poolDetails}
            poolEpisodes={poolEpisodes}
            rdPhases={rdPhases}
            selectedPoolId={selectedPoolId}
            onSelectPool={setSelectedPoolId}
            pendingEpNav={pendingEpNav}
            epNavTrigger={epNavTrigger}
          />
        </div>
      </div>
    </div>
  );
}

function MyPerformanceTimeline({
  results,
  pools,
  poolEpisodes,
  mineIds,
  rdPhases,
  onNavigateEpisode,
}: {
  results: RankedResult[];
  pools: PolicyPoolPublic[];
  poolEpisodes: Record<string, V2EpisodeRequestRow[]>;
  mineIds: Set<string>;
  rdPhases: { label?: string }[];
  onNavigateEpisode: (poolId: string, epIdx: number) => void;
}) {
  type EpBar = {
    score: number;
    stageIdx: number;
    poolId: string;
    epIdx: number;
  };
  type StageGroup = {
    label: string;
    bars: EpBar[];
    poolId: string;
    scores: number[];
  };

  const { stages, allBars, maxScore } = useMemo(() => {
    const groups: StageGroup[] = [];
    const all: EpBar[] = [];
    let globalMax = 0;
    for (let i = 0; i < pools.length; i++) {
      const pool = pools[i];
      const label = rdPhases[i]?.label ?? pool.label ?? `Stage ${i + 1}`;
      const episodes = poolEpisodes[pool.id] ?? [];
      const stageBars: EpBar[] = [];
      const scores: number[] = [];
      for (let epIdx = 0; epIdx < episodes.length; epIdx++) {
        const ep = episodes[epIdx];
        for (const score of ep.scores) {
          const participant = ep.participants.find(
            (p) => p.policy_version_id === score.policy_version_id,
          );
          if (participant?.player_id && mineIds.has(participant.player_id)) {
            const bar = {
              score: score.score,
              stageIdx: i,
              poolId: pool.id,
              epIdx,
            };
            stageBars.push(bar);
            all.push(bar);
            scores.push(score.score);
            if (score.score > globalMax) globalMax = score.score;
          }
        }
      }
      if (stageBars.length > 0)
        groups.push({ label, bars: stageBars, poolId: pool.id, scores });
    }
    return { stages: groups, allBars: all, maxScore: globalMax };
  }, [pools, poolEpisodes, mineIds, rdPhases]);

  const [hoveredBar, setHoveredBar] = useState<number | null>(null);
  const hasEpisodeData = allBars.length > 0;
  const best =
    results.length > 0
      ? results.reduce((a, b) => (a.rank < b.rank ? a : b))
      : null;

  return (
    <section className="border-l-2 border-[var(--accent-strong)] pl-5">
      <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
        Your Performance
      </h2>

      <div
        className={
          hasEpisodeData
            ? "mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-8"
            : "mt-2"
        }
      >
        <div className="min-w-0">
          {best && (
            <div className="flex items-baseline gap-3">
              <span className="text-[28px] font-[var(--font-serif)] font-semibold text-[var(--ink)] tabular-nums">
                #{best.rank}
              </span>
              <span className="text-[22px] font-[var(--font-serif)] font-semibold text-[var(--ink)]">
                {best.player?.name ?? "—"}
              </span>
              <span
                className="text-[11px] text-[var(--fg-muted)]"
                style={{ fontFamily: "var(--font-mono)" }}
              >
                {best.policy_version.label}
              </span>
            </div>
          )}

          {results.length > 1 && (
            <div className="mt-1 flex flex-wrap gap-x-4 gap-y-0 text-[12px] text-[var(--fg-muted)]">
              {results
                .filter((r) => r !== best)
                .map((r) => (
                  <span key={r.id}>
                    #{r.rank} {r.player?.name ?? "—"} · {r.score.toFixed(2)}
                  </span>
                ))}
            </div>
          )}

          {hasEpisodeData && (
            <div className="mt-3 flex gap-6">
              {stages.map((stage, si) => {
                const avg =
                  stage.scores.reduce((a, b) => a + b, 0) / stage.scores.length;
                const min = Math.min(...stage.scores);
                const max = Math.max(...stage.scores);
                const isFinal = si === stages.length - 1;
                return (
                  <div key={stage.poolId}>
                    <div className="text-[11px] font-semibold tracking-[0.04em] text-[var(--fg-muted)] uppercase">
                      {stage.label}
                    </div>
                    <div
                      className={`mt-0.5 text-[20px] font-[var(--font-serif)] tabular-nums text-[var(--ink)]${isFinal ? "font-bold" : ""}`}
                    >
                      {avg.toFixed(2)}
                    </div>
                    <div className="text-[10px] text-[var(--fg-muted)] tabular-nums">
                      {stage.scores.length} ep
                      {stage.scores.length !== 1 ? "s" : ""}
                      {stage.scores.length > 1 &&
                        ` · ${min.toFixed(1)}–${max.toFixed(1)}`}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {hasEpisodeData && (
          <div className="min-w-0">
            <div className="flex items-end gap-4">
              {stages.map((stage) => (
                <div key={stage.poolId} className="min-w-0">
                  <div
                    className="flex items-end gap-[3px]"
                    style={{ height: 96 }}
                  >
                    {stage.bars.map((b, i) => {
                      const globalIdx = allBars.indexOf(b);
                      const pct = maxScore > 0 ? (b.score / maxScore) * 100 : 0;
                      const isHovered = hoveredBar === globalIdx;
                      return (
                        <button
                          key={i}
                          type="button"
                          className="relative w-[14px] shrink-0 rounded-t-[1px] transition-opacity hover:opacity-100"
                          style={{
                            height: `${Math.max(pct, 4)}%`,
                            background: "var(--ink)",
                            opacity: isHovered ? 1 : 0.7,
                          }}
                          onMouseEnter={() => setHoveredBar(globalIdx)}
                          onMouseLeave={() => setHoveredBar(null)}
                          onClick={() => onNavigateEpisode(b.poolId, b.epIdx)}
                        >
                          {isHovered && (
                            <span className="absolute bottom-full left-1/2 mb-1 -translate-x-1/2 rounded bg-[var(--ink)] px-1.5 py-0.5 text-[10px] whitespace-nowrap text-white tabular-nums">
                              {b.score.toFixed(1)}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                  <div className="mt-1 text-center text-[10px] text-[var(--fg-muted)]">
                    {stage.label}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function OverallStandings({ ranked }: { ranked: RankedResult[] }) {
  const { setDetailView } = useV2Explorer();

  return (
    <section>
      <div className="mb-3 flex items-baseline gap-3">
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
          <div className="flex items-center gap-4 border-b border-[var(--fg)] pb-1 text-[11px] font-medium tracking-[0.05em] text-[var(--fg-muted)] uppercase">
            <span className="w-8 shrink-0 text-right">#</span>
            <span className="min-w-0 flex-1">Player</span>
            <span className="shrink-0 text-right tabular-nums">Score</span>
          </div>
          {ranked.map((r) => {
            const medalColor =
              r.rank === 1
                ? "var(--ink-gold)"
                : r.rank === 2
                  ? "var(--fg-subtle)"
                  : r.rank === 3
                    ? "var(--ink-terracotta)"
                    : undefined;
            return (
              <div
                key={r.id}
                role="button"
                tabIndex={0}
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a, button")) return;
                  if (r.player)
                    setDetailView({ type: "player", id: r.player.id });
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    if (r.player)
                      setDetailView({ type: "player", id: r.player.id });
                  }
                }}
                className={clsx(
                  "flex cursor-pointer items-center gap-4 border-b border-[rgba(0,0,0,0.06)] py-[6px] text-[14px] transition-colors hover:bg-[var(--surface-alt)]",
                  r.__mine && "row-mine",
                )}
              >
                <span
                  className="w-8 shrink-0 text-right text-[18px] font-[var(--font-serif)] font-semibold tabular-nums"
                  style={{ color: medalColor ?? "var(--fg)" }}
                >
                  {r.rank}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate">
                    {r.player ? (
                      <button
                        type="button"
                        onClick={() =>
                          setDetailView({ type: "player", id: r.player!.id })
                        }
                        className="mine-name font-[var(--font-serif)] hover:underline"
                        style={{ color: medalColor ?? "var(--fg)" }}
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
                  <a
                    href={`/observatory/policies/versions/${r.policy_version.id}`}
                    className="block truncate text-[11px] text-[var(--fg-muted)] no-underline hover:underline"
                    style={{ fontFamily: "var(--font-mono)" }}
                  >
                    {r.policy_version.label}
                  </a>
                </span>
                <span
                  className="shrink-0 text-right tabular-nums"
                  style={{ color: medalColor ?? "var(--fg-muted)" }}
                >
                  {Math.round(r.score)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

function EpisodesPanel({
  pools,
  poolDetails,
  poolEpisodes,
  rdPhases,
  selectedPoolId,
  onSelectPool,
  pendingEpNav,
  epNavTrigger,
}: {
  pools: PolicyPoolPublic[];
  poolDetails: Record<string, PoolDetailPublic>;
  poolEpisodes: Record<string, V2EpisodeRequestRow[]>;
  rdPhases: { label?: string }[];
  selectedPoolId: string | null;
  onSelectPool: (id: string) => void;
  pendingEpNav: React.MutableRefObject<{
    poolId: string;
    epIdx: number;
  } | null>;
  epNavTrigger: number;
}) {
  const [currentIdx, setCurrentIdx] = useState(0);
  const pendingIdx = useRef<number | null>(null);
  const [barPhase, setBarPhase] = useState<"ready" | "zero">("ready");

  const episodes = selectedPoolId
    ? (poolEpisodes[selectedPoolId] ?? null)
    : null;
  const ordered = episodes ?? [];

  useEffect(() => {
    if (
      pendingEpNav.current != null &&
      pendingEpNav.current.poolId === selectedPoolId
    ) {
      setCurrentIdx(
        Math.min(pendingEpNav.current.epIdx, Math.max(0, ordered.length - 1)),
      );
      pendingEpNav.current = null;
    } else if (pendingIdx.current != null) {
      setBarPhase("zero");
      setCurrentIdx(
        Math.min(pendingIdx.current, Math.max(0, ordered.length - 1)),
      );
      pendingIdx.current = null;
    } else {
      setCurrentIdx(Math.max(0, ordered.length - 1));
    }
  }, [selectedPoolId, ordered.length, epNavTrigger]);

  useEffect(() => {
    if (barPhase === "zero") {
      const id = requestAnimationFrame(() => setBarPhase("ready"));
      return () => cancelAnimationFrame(id);
    }
  }, [barPhase]);

  const ep = ordered[currentIdx];
  const selectedPoolIdx = selectedPoolId
    ? pools.findIndex((p) => p.id === selectedPoolId)
    : -1;
  const selectedPool = selectedPoolIdx >= 0 ? pools[selectedPoolIdx] : null;
  const stageName =
    selectedPoolIdx >= 0
      ? (rdPhases[selectedPoolIdx]?.label ??
        selectedPool?.label ??
        `Stage ${selectedPoolIdx + 1}`)
      : "";
  const poolType = selectedPool?.pool_type ?? "";
  const modName = selectedPool?.mod?.name ?? "";
  const subParts: string[] = [poolType, modName];
  if (ep) {
    if (ep.seed != null) subParts.push(`seed ${ep.seed}`);
    if (ep.env_config_name) subParts.push(ep.env_config_name);
  }

  const prevPoolId = selectedPoolIdx > 0 ? pools[selectedPoolIdx - 1].id : null;
  const nextPoolId =
    selectedPoolIdx < pools.length - 1 ? pools[selectedPoolIdx + 1].id : null;
  const canPrev = currentIdx > 0 || !!prevPoolId;
  const canNext = currentIdx < ordered.length - 1 || !!nextPoolId;

  function goPrev() {
    if (currentIdx > 0) {
      setCurrentIdx((i) => i - 1);
    } else if (prevPoolId) {
      onSelectPool(prevPoolId);
    }
  }

  function goNext() {
    if (currentIdx < ordered.length - 1) {
      setCurrentIdx((i) => i + 1);
    } else if (nextPoolId) {
      pendingIdx.current = 0;
      onSelectPool(nextPoolId);
    }
  }

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <div>
          <div className="flex items-baseline gap-1">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              {stageName}: Episode {ep ? currentIdx + 1 : ""}
            </h2>
            {ordered.length > 0 && (
              <span className="text-[14px] text-[var(--fg-muted)]">
                /{ordered.length}
              </span>
            )}
          </div>
          <div className="mt-0.5 text-[12px] text-[var(--fg-muted)]">
            {subParts.filter(Boolean).join(" · ")}
          </div>
        </div>
        <div className="flex items-center gap-3">
          {pools.length > 0 && (
            <div
              role="tablist"
              aria-label="Stages"
              className="flex items-center gap-0"
            >
              {pools.map((pool, i) => {
                const label =
                  rdPhases[i]?.label ?? pool.label ?? `Stage ${i + 1}`;
                const isActive = pool.id === selectedPoolId;
                const stageEps = poolEpisodes[pool.id] ?? [];
                const realPct =
                  isActive && stageEps.length > 0
                    ? ((currentIdx + 1) / stageEps.length) * 100
                    : 0;
                const fillPct = barPhase === "zero" ? 0 : realPct;
                return (
                  <button
                    key={pool.id}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    onClick={() => onSelectPool(pool.id)}
                    className={clsx(
                      "relative px-3 py-1 text-[11px] font-semibold tracking-[0.04em] transition-colors",
                      isActive
                        ? "text-[var(--ink)]"
                        : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
                    )}
                  >
                    {label}
                    {isActive && (
                      <div className="absolute right-0 bottom-0 left-0 h-[2px] overflow-hidden bg-[rgba(0,0,0,0.06)]">
                        <div
                          className="h-full bg-[var(--ink-terracotta)]"
                          style={{
                            width: `${fillPct}%`,
                            transition:
                              barPhase === "ready" ? "width 200ms" : "none",
                          }}
                        />
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              aria-label="Previous episode"
              onClick={goPrev}
              disabled={!canPrev}
              className="rounded-[3px] border border-[var(--border-strong)] px-3 py-2 text-[16px] leading-none text-[var(--fg-muted)] transition-colors hover:bg-[var(--surface-alt)] hover:text-[var(--fg)] disabled:opacity-30"
            >
              ←
            </button>
            <button
              type="button"
              aria-label="Next episode"
              onClick={goNext}
              disabled={!canNext}
              className="rounded-[3px] border border-[var(--border-strong)] px-3 py-2 text-[16px] leading-none text-[var(--fg-muted)] transition-colors hover:bg-[var(--surface-alt)] hover:text-[var(--fg)] disabled:opacity-30"
            >
              →
            </button>
          </div>
        </div>
      </div>

      {episodes == null ? (
        <SkeletonRows count={5} />
      ) : ordered.length === 0 ? (
        <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No episodes in this stage yet.
        </div>
      ) : ep ? (
        <EpisodeCard key={ep.id} ep={ep} hideEyebrow />
      ) : null}
    </div>
  );
}
