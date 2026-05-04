"use client";

import { useEffect, useMemo, useState } from "react";

import type {
  LeaderboardEntryPublic,
  LeaderboardRecentRoundPublic,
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
import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { useMineIds } from "../hooks/useMineIds";
import { apiGet, formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

const ROUNDS_FETCH_LIMIT = 200;

export function DivisionDetail({ divisionId }: { divisionId: string }) {
  const { data, refreshData, setDetailView, setActiveTab } = useV2Explorer();
  const mineIds = useMineIds();
  const [roundsPage, setRoundsPage] = useState<RoundListPublic | null>(null);
  const [roundsLoading, setRoundsLoading] = useState(true);
  const [roundsRefreshKey, setRoundsRefreshKey] = useState(0);
  const [hideFailed, setHideFailed] = useState(true);

  const division = data.divisions.find((d) => d.id === divisionId);
  const league = division
    ? data.leagues.find((l) => l.id === division.league.id)
    : undefined;

  const { data: leaderboard } = useDivisionLeaderboard(division?.id ?? null, {
    includeRecentRounds: 200,
  });
  const myRoundIds = useMemo(() => {
    const ids = new Set<string>();
    if (!leaderboard) return ids;
    for (const entry of leaderboard) {
      if (entry.player_id && mineIds.has(entry.player_id)) {
        for (const rr of entry.recent_rounds ?? []) ids.add(rr.id);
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

  const divPlacements = data.leaguePolicyMemberships.filter(
    (p) => p.division.id === division.id && p.is_active,
  );
  const allRounds = roundsPage?.entries ?? [];
  const divRounds = hideFailed
    ? allRounds.filter((r) => r.status !== "failed")
    : allRounds;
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
      />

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
          const iconMap: Record<string, React.ReactNode> = {
            round_schedule: (
              <svg
                width="20"
                height="20"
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
                width="20"
                height="20"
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
                width="20"
                height="20"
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
                width="20"
                height="20"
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
                        {iconMap[key] ?? null}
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
                {totalRounds} total
              </span>
            </div>
            <div className="flex items-center gap-3">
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
          ) : divRounds.length === 0 ? (
            <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
              No rounds yet.
            </div>
          ) : (
            <div className="ink-scroll-y max-h-[600px] overflow-x-hidden">
              {divRounds.map((r: RoundPublic) => {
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
  const [hoveredBar, setHoveredBar] = useState<number | null>(null);
  const hasRounds = recentRounds.length > 0;
  const maxRank = hasRounds ? Math.max(...recentRounds.map((r) => r.rank!)) : 1;

  const iconMap: Record<string, React.ReactNode> = {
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
          {hasRounds && (
            <div
              className="mt-1 flex items-end gap-[3px]"
              style={{ height: 72 }}
            >
              {recentRounds.map((r, i) => {
                const pct =
                  maxRank > 0 ? ((maxRank - r.rank! + 1) / maxRank) * 100 : 50;
                const isHovered = hoveredBar === i;
                return (
                  <button
                    key={r.id}
                    type="button"
                    className="relative w-[14px] shrink-0 rounded-t-[1px] transition-opacity hover:opacity-100"
                    style={{
                      height: `${Math.max(pct, 6)}%`,
                      background: "var(--ink)",
                      opacity: isHovered ? 1 : 0.7,
                    }}
                    onMouseEnter={() => setHoveredBar(i)}
                    onMouseLeave={() => setHoveredBar(null)}
                    onClick={() => onRoundClick(r.id)}
                  >
                    {isHovered && (
                      <span className="absolute bottom-full left-1/2 mb-1 -translate-x-1/2 rounded bg-[var(--ink)] px-1.5 py-0.5 text-[10px] whitespace-nowrap text-white tabular-nums">
                        #{r.rank} · R{r.round_number}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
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
                      {iconMap[key] ?? null}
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
