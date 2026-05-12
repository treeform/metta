"use client";

import { useEffect, useMemo, useState } from "react";

import type {
  LeaderboardEntryPublic,
  LeaderboardRecentRoundPublic,
  LeaguePolicyMembershipPublic,
  RoundListPublic,
  RoundPublic,
} from "@observatory/lib/api";
import { Tooltip } from "@observatory/components/Tooltip";

import { DetailHeader } from "../components/DetailHeader";
import { DivisionLeaderboard } from "../components/DivisionLeaderboard";
import {
  Chip,
  SkeletonRows,
  StatusDot,
  toneForStatus,
} from "../components/primitives";
import { SubmitPolicyForm } from "../components/SubmitPolicyForm";
import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { useMineIds } from "../hooks/useMineIds";
import { apiGet, formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

const ROUNDS_FETCH_LIMIT = 200;

const COMMISSIONER_ICONS: Record<string, React.ReactNode> = {
  round_schedule: (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="12" cy="12" r="10" />
      <polyline points="12 6 12 12 16 14" />
    </svg>
  ),
  leaderboard_rules: (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12 20V10" />
      <path d="M18 20V4" />
      <path d="M6 20v-4" />
    </svg>
  ),
  round_structure: (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <rect x="3" y="3" width="7" height="7" />
      <rect x="14" y="3" width="7" height="7" />
      <rect x="3" y="14" width="7" height="7" />
      <rect x="14" y="14" width="7" height="7" />
    </svg>
  ),
  next_round: (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="12" cy="12" r="10" />
      <polygon points="10 8 16 12 10 16 10 8" />
    </svg>
  ),
};

export function DivisionDetail({ divisionId }: { divisionId: string }) {
  const { data, refreshData, setDetailView, setActiveTab } = useV2Explorer();
  const mineIds = useMineIds();
  const [roundsPage, setRoundsPage] = useState<RoundListPublic | null>(null);
  const [roundsLoading, setRoundsLoading] = useState(true);
  const [roundsRefreshKey, setRoundsRefreshKey] = useState(0);
  const [hideFailed, setHideFailed] = useState(false);
  const [showOnlyMine, setShowOnlyMine] = useState(false);
  const [divMemberships, setDivMemberships] = useState<
    LeaguePolicyMembershipPublic[]
  >([]);

  const division = data.divisions.find((d) => d.id === divisionId);
  const league = division
    ? data.leagues.find((l) => l.id === division.league.id)
    : undefined;
  const coworldId = league
    ? (data.games.find((g) => g.id === league.game.id)?.coworld_id ?? null)
    : null;

  const { data: leaderboard } = useDivisionLeaderboard(division?.id ?? null, {
    includeRecentRounds: 200,
  });
  const myRoundIds = useMemo(() => {
    const ids = new Set<string>();
    if (!leaderboard) return ids;
    for (const entry of leaderboard) {
      if (entry.player_id && mineIds.has(entry.player_id)) {
        for (const rr of entry.recent_rounds ?? []) {
          if (rr.rank != null) ids.add(rr.id);
        }
      }
    }
    return ids;
  }, [leaderboard, mineIds]);

  useEffect(() => {
    if (!division) return;
    let cancelled = false;
    setRoundsLoading(true);
    void apiGet<RoundListPublic>(
      `/v2/rounds?division_id=${division.id}&limit=${ROUNDS_FETCH_LIMIT}&offset=0`,
    ).then((page) => {
      if (cancelled) return;
      setRoundsPage(page);
      setRoundsLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [division, roundsRefreshKey]);

  useEffect(() => {
    if (!division) return;
    let cancelled = false;
    void apiGet<LeaguePolicyMembershipPublic[]>(
      `/v2/league-policy-memberships?division_id=${division.id}&limit=200`,
    ).then((mem) => {
      if (!cancelled) setDivMemberships(mem);
    });
    return () => {
      cancelled = true;
    };
  }, [division]);

  if (!division) {
    return (
      <div className="py-16 text-center">
        <div className="text-[15px] text-[var(--fg-muted)]">
          Division not found
        </div>
        <button
          type="button"
          onClick={() => setActiveTab("leagues")}
          className="mt-3 text-[13px] font-semibold text-[var(--accent-strong)] hover:underline"
        >
          Back to Leagues
        </button>
      </div>
    );
  }

  const divPlacements = useMemo(
    () => divMemberships.filter((p) => p.is_active),
    [divMemberships],
  );
  const allRounds = roundsPage?.entries ?? [];

  const { runningRound, lastCompleted, nextRoundText } = useMemo(() => {
    const running = allRounds.find((r) => r.status === "running") ?? null;
    const completedAts = allRounds
      .map((r) => r.completed_at)
      .filter((d): d is string => d != null);
    const mostRecent =
      completedAts.length > 0
        ? completedAts.sort((a, b) => b.localeCompare(a))[0]
        : null;
    const next =
      (division.commissioner_description?.next_round as string | undefined) ??
      null;
    return {
      runningRound: running,
      lastCompleted: mostRecent,
      nextRoundText: next,
    };
  }, [allRounds, division.commissioner_description]);

  const filteredRounds = useMemo(() => {
    let rounds = allRounds;
    if (hideFailed) {
      rounds = rounds.filter((r) => r.status !== "failed");
    }
    if (showOnlyMine && myRoundIds.size > 0) {
      rounds = rounds.filter((r) => myRoundIds.has(r.id));
    }
    return rounds;
  }, [allRounds, hideFailed, myRoundIds, showOnlyMine]);
  const displayedRoundCount = filteredRounds.length;
  const totalRounds = roundsPage?.total_count ?? 0;
  const commissionerDescription = division.commissioner_description;
  const reloadRounds = () => setRoundsRefreshKey((key) => key + 1);

  const myEntry: LeaderboardEntryPublic | null = useMemo(() => {
    if (!leaderboard) return null;
    return (
      leaderboard.find((e) => e.player_id && mineIds.has(e.player_id)) ?? null
    );
  }, [leaderboard, mineIds]);

  const myRank = useMemo(() => {
    if (!leaderboard || !myEntry) return null;
    const sorted = [...leaderboard].sort((a, b) => b.avg_score - a.avg_score);
    const idx = sorted.findIndex((e) => e.player_id === myEntry.player_id);
    return idx >= 0 ? idx + 1 : null;
  }, [leaderboard, myEntry]);

  const myRecentRounds: LeaderboardRecentRoundPublic[] = useMemo(() => {
    if (!myEntry?.recent_rounds) return [];
    return [...myEntry.recent_rounds]
      .filter((r) => r.rank != null && r.status === "completed")
      .sort((a, b) => a.round_number - b.round_number);
  }, [myEntry]);

  const subtitle =
    division.description ||
    `Level ${division.level} · ${divPlacements.length} active player${divPlacements.length !== 1 ? "s" : ""} · ${totalRounds} round${totalRounds !== 1 ? "s" : ""}`;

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
            label: league?.game.name ?? "Game",
            onClick: league
              ? () => setDetailView({ type: "game", id: league.game.id })
              : undefined,
          },
          {
            label: league?.name ?? "League",
            onClick: league
              ? () => setDetailView({ type: "league", id: league.id })
              : undefined,
          },
          { label: division.name },
        ]}
        title={division.name}
        subtitle={subtitle}
        right={
          coworldId ? (
            <button
              type="button"
              onClick={() => setDetailView({ type: "coworld", id: coworldId })}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1.5 text-[12px] font-semibold text-[var(--fg-muted)] hover:text-[var(--accent-strong)]"
            >
              View coworld →
            </button>
          ) : null
        }
      />

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-[var(--fg-muted)]">
        <span>
          {divPlacements.length} active player
          {divPlacements.length !== 1 ? "s" : ""}
        </span>
        {runningRound && (
          <span>Round #{runningRound.round_number} running</span>
        )}
        {lastCompleted && <span>Last completed {timeAgo(lastCompleted)}</span>}
        {nextRoundText && <span>Next: {nextRoundText}</span>}
      </div>

      {league && (
        <section className="card p-5">
          <SubmitPolicyForm
            leagueId={league.id}
            onDone={() => void refreshData()}
            title="Submit to League"
            variant="inline"
            instanceId={`division-detail-submit-${division.id}-${league.id}`}
          />
        </section>
      )}

      {myEntry && (
        <DivisionMyPerformance
          entry={myEntry}
          rank={myRank}
          recentRounds={myRecentRounds}
          commissionerDescription={commissionerDescription}
          onRoundClick={(roundId) =>
            setDetailView({ type: "round", id: roundId })
          }
        />
      )}

      {!myEntry &&
        commissionerDescription &&
        (() => {
          return (
            <div>
              {[
                "next_round",
                ...Object.keys(commissionerDescription).filter(
                  (k) => k !== "next_round",
                ),
              ].map((key) => {
                const value =
                  commissionerDescription[
                    key as keyof typeof commissionerDescription
                  ];
                if (!value && key !== "next_round") return null;
                const label = key
                  .replace(/_/g, " ")
                  .replace(/\b\w/g, (c) => c.toUpperCase());
                return (
                  <Tooltip key={key} render={() => label} placement="left">
                    <div className="flex cursor-default items-center gap-3 py-0.5 opacity-70 transition-opacity hover:opacity-100">
                      <span className="shrink-0 text-[var(--fg-muted)]">
                        {COMMISSIONER_ICONS[key] ?? null}
                      </span>
                      <span className="text-[13px] font-[var(--font-serif)] text-[var(--fg-muted)]">
                        {value ?? (
                          <span className="text-[var(--fg-muted)] italic">
                            No timer, please refer to schedule.
                          </span>
                        )}
                      </span>
                    </div>
                  </Tooltip>
                );
              })}
            </div>
          );
        })()}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section>
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Leaderboard
            </h2>
            <span className="text-[11.5px] text-[var(--fg-muted)]">
              {divPlacements.length} active player
              {divPlacements.length !== 1 ? "s" : ""}
            </span>
          </div>
          <DivisionLeaderboard divisionId={division.id} />
        </section>

        <section className="border-l border-[var(--border)]">
          <div className="mb-3 flex items-center justify-between gap-3 pl-5">
            <div className="flex items-center gap-3">
              <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
                Rounds
              </h2>
              <span className="text-[11.5px] text-[var(--fg-muted)]">
                {showOnlyMine && myRoundIds.size > 0
                  ? `${displayedRoundCount} of ${totalRounds}`
                  : `${totalRounds} total`}
              </span>
            </div>
            <div className="flex items-center gap-3">
              {myRoundIds.size > 0 && (
                <button
                  type="button"
                  onClick={() => setShowOnlyMine((v) => !v)}
                  className="text-[11px] font-[var(--font-serif)] text-[var(--fg-muted)] italic transition-colors hover:text-[var(--fg)]"
                >
                  {showOnlyMine ? "view all" : "only you"}
                </button>
              )}
              <button
                type="button"
                onClick={() => setHideFailed((h) => !h)}
                className="text-[11px] font-[var(--font-serif)] text-[var(--fg-muted)] italic transition-colors hover:text-[var(--fg)]"
              >
                {hideFailed ? "show failed" : "hide failed"}
              </button>
            </div>
          </div>

          {roundsLoading ? (
            <SkeletonRows count={5} />
          ) : filteredRounds.length === 0 ? (
            <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
              {myRoundIds.size > 0
                ? "You haven't participated in any recent rounds."
                : "No rounds yet."}
            </div>
          ) : (
            <div className="ink-scroll-y max-h-[600px] overflow-x-hidden">
              {filteredRounds.map((r: RoundPublic) => {
                const isMine = myRoundIds.has(r.id);
                return (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => setDetailView({ type: "round", id: r.id })}
                    className="group flex w-full items-center justify-between gap-3 border-b border-[rgba(0,0,0,0.06)] py-2 pl-5 text-left transition-colors hover:bg-[var(--surface-alt)]"
                  >
                    <div className="min-w-0">
                      <span className="text-[15px] font-[var(--font-serif)] text-[var(--ink)]">
                        Round #{r.round_number}
                      </span>
                      <div className="mt-0.5 text-[11px] text-[var(--fg-muted)]">
                        {r.completed_at
                          ? formatDate(r.completed_at)
                          : r.started_at
                            ? `Started ${formatDate(r.started_at)}`
                            : formatDate(r.created_at)}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 pr-3">
                      <Chip tone={toneForStatus(r.status)}>
                        <StatusDot status={r.status} /> {r.status}
                      </Chip>
                      {isMine && <Chip tone="info">You</Chip>}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

const ROLLING_WINDOW = 20;

function computeRollingAverage(
  rounds: LeaderboardRecentRoundPublic[],
): { roundNumber: number; avg: number; id: string }[] {
  const scored = rounds.filter(
    (r) => r.score != null && r.status === "completed",
  );
  const points: { roundNumber: number; avg: number; id: string }[] = [];
  for (let i = 0; i < scored.length; i++) {
    const windowStart = Math.max(0, i - ROLLING_WINDOW + 1);
    const window = scored.slice(windowStart, i + 1);
    const avg = window.reduce((sum, r) => sum + r.score!, 0) / window.length;
    points.push({ roundNumber: scored[i].round_number, avg, id: scored[i].id });
  }
  return points;
}

function DivisionMyPerformance({
  entry,
  rank,
  recentRounds,
  commissionerDescription,
  onRoundClick,
}: {
  entry: LeaderboardEntryPublic;
  rank: number | null;
  recentRounds: LeaderboardRecentRoundPublic[];
  commissionerDescription:
    | {
        round_schedule: string;
        next_round?: string | null;
        round_structure: string;
        leaderboard_rules: string;
      }
    | null
    | undefined;
  onRoundClick: (roundId: string) => void;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const rollingAvg = useMemo(
    () => computeRollingAverage(recentRounds),
    [recentRounds],
  );
  const hasData = rollingAvg.length > 1;

  return (
    <section className="border-l-2 border-[var(--accent-strong)] pl-5">
      <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
        Your Performance
      </h2>

      <div className="mt-1 grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-8">
        <div className="min-w-0">
          {rank != null && (
            <div className="flex items-baseline gap-3">
              <span className="text-[28px] font-[var(--font-serif)] font-semibold text-[var(--ink)] tabular-nums">
                #{rank}
              </span>
              <span className="text-[22px] font-[var(--font-serif)] font-semibold text-[var(--ink)]">
                {entry.player_name ?? "—"}
              </span>
            </div>
          )}
          <div className="flex gap-6 text-[12px] text-[var(--fg-muted)]">
            <span>{entry.avg_score.toFixed(2)} avg</span>
            <span>
              {entry.rounds_played} round{entry.rounds_played !== 1 ? "s" : ""}
            </span>
          </div>
          {hasData && (
            <RollingAverageSparkline
              points={rollingAvg}
              hoveredIdx={hoveredIdx}
              onHover={setHoveredIdx}
              onClickPoint={(id) => onRoundClick(id)}
            />
          )}
        </div>

        {commissionerDescription && (
          <div className="flex shrink-0 flex-col justify-start gap-0.5">
            {[
              "next_round",
              ...Object.keys(commissionerDescription).filter(
                (k) => k !== "next_round",
              ),
            ].map((key) => {
              const value =
                commissionerDescription[
                  key as keyof typeof commissionerDescription
                ];
              if (!value && key !== "next_round") return null;
              const label = key
                .replace(/_/g, " ")
                .replace(/\b\w/g, (c) => c.toUpperCase());
              return (
                <Tooltip key={key} render={() => label} placement="left">
                  <div className="flex cursor-default items-start gap-2 py-0.5 opacity-70 transition-opacity hover:opacity-100">
                    <span className="mt-[2px] shrink-0 text-[var(--fg-muted)]">
                      {COMMISSIONER_ICONS[key] ?? null}
                    </span>
                    <span className="text-[12px] leading-[1.4] font-[var(--font-serif)] text-[var(--fg-muted)]">
                      {value ?? (
                        <span className="text-[var(--fg-muted)] italic">
                          No timer.
                        </span>
                      )}
                    </span>
                  </div>
                </Tooltip>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

const SPARK_W = 280;
const SPARK_H = 64;
const SPARK_PAD = 4;

function RollingAverageSparkline({
  points,
  hoveredIdx,
  onHover,
  onClickPoint,
}: {
  points: { roundNumber: number; avg: number; id: string }[];
  hoveredIdx: number | null;
  onHover: (idx: number | null) => void;
  onClickPoint: (id: string) => void;
}) {
  const minVal = Math.min(...points.map((p) => p.avg));
  const maxVal = Math.max(...points.map((p) => p.avg));
  const range = maxVal - minVal || 1;

  const toX = (i: number) =>
    SPARK_PAD +
    (i / Math.max(points.length - 1, 1)) * (SPARK_W - SPARK_PAD * 2);
  const toY = (val: number) =>
    SPARK_H - SPARK_PAD - ((val - minVal) / range) * (SPARK_H - SPARK_PAD * 2);

  const pathD = points
    .map(
      (p, i) =>
        `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(p.avg).toFixed(1)}`,
    )
    .join(" ");

  const hovered = hoveredIdx != null ? points[hoveredIdx] : null;

  return (
    <div className="relative mt-2" style={{ width: SPARK_W, height: SPARK_H }}>
      <svg
        width={SPARK_W}
        height={SPARK_H}
        className="overflow-visible"
        onMouseLeave={() => onHover(null)}
      >
        <path
          d={pathD}
          fill="none"
          stroke="var(--ink)"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity={0.7}
        />
        {points.map((p, i) => (
          <circle
            key={p.id}
            cx={toX(i)}
            cy={toY(p.avg)}
            r={hoveredIdx === i ? 4 : i === points.length - 1 ? 3 : 0}
            fill="var(--ink)"
            className="cursor-pointer"
            onMouseEnter={() => onHover(i)}
            onClick={() => onClickPoint(p.id)}
          />
        ))}
        {/* Invisible hit targets for hover */}
        {points.map((p, i) => (
          <rect
            key={`hit-${p.id}`}
            x={toX(i) - SPARK_W / points.length / 2}
            y={0}
            width={SPARK_W / points.length}
            height={SPARK_H}
            fill="transparent"
            onMouseEnter={() => onHover(i)}
            onClick={() => onClickPoint(p.id)}
            className="cursor-pointer"
          />
        ))}
      </svg>
      {hovered && hoveredIdx != null && (
        <span
          className="pointer-events-none absolute -translate-x-1/2 rounded bg-[var(--ink)] px-1.5 py-0.5 text-[10px] whitespace-nowrap text-white tabular-nums"
          style={{
            left: toX(hoveredIdx),
            top: toY(hovered.avg) - 20,
          }}
        >
          {hovered.avg.toFixed(2)} avg · R{hovered.roundNumber}
        </span>
      )}
    </div>
  );
}

function timeAgo(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime();
  if (isNaN(ms) || ms < 0) return "just now";
  const minutes = Math.floor(ms / 60000);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}
