"use client";

import clsx from "clsx";
import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { useMemo } from "react";

import type {
  LeaguePolicyMembershipPublic,
  LeaguePublic,
  LeagueSubmissionPublic,
  PlayerResponse,
} from "@observatory/lib/api";

import type { DivisionLadderEntryPublic } from "../hooks/useLeagueLadders";

// TODO: Local type stand-in. Once the v2 backend models are in the OpenAPI
// spec, import from @observatory/lib/api and delete this.
export type LeaderboardRecentRoundPublic = {
  id: string;
  round_number: number;
  rank: number | null;
  status: string;
  completed_at: string | null;
  started_at: string | null;
};

import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";
import { Chip } from "./primitives";
import { SubmitPolicyForm } from "./SubmitPolicyForm";

export type LeagueCardVariant = "ranked" | "placing" | "not_entered";

function leagueEyebrow(league: LeaguePublic) {
  return `${league.game.name} · ${league.name}`;
}

function divisionChipTone(name: string): "bronze" | "silver" | "gold" | "info" {
  const lower = name.toLowerCase();
  if (lower.includes("bronze")) return "bronze";
  if (lower.includes("silver")) return "silver";
  if (lower.includes("gold")) return "gold";
  return "info";
}

function ladderTierClass(index: number, total: number) {
  if (total <= 1) return "ladder-neutral";
  if (index === 0) return "ladder-bronze";
  if (index === total - 1) return "ladder-gold";
  if (index === Math.floor((total - 1) / 2)) return "ladder-silver";
  return "ladder-neutral";
}

function useNavigate() {
  const { setActiveTab, setDetailView } = useV2Explorer();
  return {
    goLeague: (leagueId: string) => {
      setActiveTab("leagues");
      setDetailView({ type: "league", id: leagueId });
    },
    goDivision: (divisionId: string) => {
      setActiveTab("divisions");
      setDetailView({ type: "division", id: divisionId });
    },
    goRound: (roundId: string) => {
      setActiveTab("rounds");
      setDetailView({ type: "round", id: roundId });
    },
  };
}

function stop(e: MouseEvent) {
  e.stopPropagation();
}

function LeagueEyebrowLink({ league }: { league: LeaguePublic }) {
  const { goLeague } = useNavigate();
  return (
    <button
      type="button"
      onClick={(e) => {
        stop(e);
        goLeague(league.id);
      }}
      className="eyebrow text-left text-[var(--accent-strong)] hover:underline focus-visible:underline focus-visible:outline-none"
    >
      {leagueEyebrow(league)}
    </button>
  );
}

function DivisionLadder({
  ladder,
  highlightDivisionId,
}: {
  ladder: DivisionLadderEntryPublic[] | undefined;
  highlightDivisionId?: string | null;
}) {
  const { goDivision } = useNavigate();
  if (!ladder || ladder.length === 0) {
    return (
      <div className="text-[11px] text-[var(--fg-subtle)] italic">
        No divisions yet.
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px]">
      {ladder.map((d, idx) => {
        const tier = ladderTierClass(idx, ladder.length);
        const active = highlightDivisionId === d.id;
        return (
          <span key={d.id} className="inline-flex items-center gap-1">
            <button
              type="button"
              onClick={(e) => {
                stop(e);
                goDivision(d.id);
              }}
              className={clsx(
                "inline-flex items-center gap-1.5 rounded-[3px] px-1 py-0.5 text-left leading-tight hover:bg-[var(--accent-soft)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none",
                active && "font-semibold",
              )}
            >
              <span className={clsx("eyebrow text-[10px]", tier)}>
                {d.name}
              </span>
              <span className="text-[11px] text-[var(--fg-muted)]">
                {d.member_count}p
              </span>
            </button>
            {idx < ladder.length - 1 ? (
              <span className="text-[var(--fg-subtle)]">▸</span>
            ) : null}
          </span>
        );
      })}
    </div>
  );
}

function CardShell({
  onClick,
  className,
  style,
  children,
}: {
  onClick?: () => void;
  className?: string;
  style?: React.CSSProperties;
  children: ReactNode;
}) {
  if (onClick) {
    const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
      if (e.target !== e.currentTarget) return;
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        onClick();
      }
    };
    return (
      <div
        role="button"
        tabIndex={0}
        onClick={onClick}
        onKeyDown={onKeyDown}
        className={clsx(
          "standing-card relative flex flex-col gap-2 p-3 text-left transition-all focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none",
          className,
        )}
        style={style}
      >
        {children}
      </div>
    );
  }
  return (
    <div
      className={clsx(
        "standing-card relative flex flex-col gap-2 p-3",
        className,
      )}
      style={style}
    >
      {children}
    </div>
  );
}

export function InPlacementsCard({
  league,
  submission,
  ladder,
}: {
  league: LeaguePublic;
  player: PlayerResponse;
  submission: LeagueSubmissionPublic;
  ladder: DivisionLadderEntryPublic[] | undefined;
}) {
  const { goLeague } = useNavigate();
  const championName = submission.policy_version.policy.name;
  return (
    <CardShell className="" onClick={() => goLeague(league.id)}>
      <LeagueEyebrowLink league={league} />
      <div className="flex items-baseline justify-between gap-3">
        <div className="text-[16px] leading-none font-semibold text-[var(--ink)]">
          {championName}
        </div>
        <div className="flex items-center gap-2 text-[13px] text-[var(--fg-muted)] italic">
          <span className="pulse-dot inline-block h-[7px] w-[7px] rounded-full bg-[var(--err)]" />
          <span>In Placements</span>
        </div>
      </div>
      <div className="text-[11px] text-[var(--fg-subtle)]">
        Submitted {formatDate(submission.created_at)}
      </div>
      <DivisionLadder ladder={ladder} />
    </CardShell>
  );
}

function RoundsStrip({
  rounds,
  totalRanked,
}: {
  rounds: LeaderboardRecentRoundPublic[];
  totalRanked: number;
}) {
  const { goRound } = useNavigate();

  // rounds come desc from API; show latest 3, displayed left-to-right (asc).
  const shown = useMemo(
    () =>
      rounds
        .slice()
        .sort((a, b) => a.round_number - b.round_number)
        .slice(-3),
    [rounds],
  );
  if (shown.length === 0) return null;

  const chartHeight = 52;
  const padY = 18; // leave room for "#N" label above the highest dot
  const n = shown.length;

  const ranksForScale = shown
    .map((r) => r.rank)
    .filter((v): v is number => v != null);
  const maxRank = Math.max(totalRanked || 1, ...ranksForScale, 1);
  // Rank 1 is best — sits at the top; rank maxRank sits at the bottom.
  const yFor = (rank: number) => {
    const frac = (rank - 1) / Math.max(1, maxRank - 1);
    return padY + frac * (chartHeight - padY - 8);
  };

  // Points positioned in "column units": x = (i + 0.5) lies at the horizontal
  // center of column i of a `repeat(n, 1fr)` grid. The connector SVG uses the
  // same coordinate space with preserveAspectRatio="none" so lines anchor to
  // those centers regardless of container width.
  const points = shown.map((r, i) => ({
    colIdx: i,
    xUnit: i + 0.5,
    y: r.rank != null ? yFor(r.rank) : null,
    rank: r.rank,
    round: r,
  }));

  return (
    <div className="flex flex-col gap-1">
      <div className="relative" style={{ height: chartHeight }}>
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full"
          viewBox={`0 0 ${n} ${chartHeight}`}
          preserveAspectRatio="none"
          aria-hidden
        >
          {points.map((p, i) => {
            const next = points[i + 1];
            if (!next || p.y == null) return null;
            const dashed =
              next.y == null ||
              p.round.status !== "completed" ||
              next.round.status !== "completed";
            const y2 = next.y ?? p.y;
            return (
              <line
                key={`seg-${i}`}
                x1={p.xUnit}
                y1={p.y}
                x2={next.xUnit}
                y2={y2}
                stroke={dashed ? "var(--fg-subtle)" : "var(--ok)"}
                strokeWidth={1.5}
                vectorEffect="non-scaling-stroke"
                strokeDasharray={dashed ? "3 3" : undefined}
              />
            );
          })}
        </svg>
        <div
          className="relative grid h-full"
          style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}
        >
          {points.map((p) =>
            p.y != null && p.rank != null ? (
              <div key={p.round.id} className="relative">
                <span
                  className="absolute left-1/2 -translate-x-1/2 text-[11px] font-semibold text-[var(--ok)]"
                  style={{ top: p.y - 16 }}
                >
                  #{p.rank}
                </span>
                <span
                  className="absolute left-1/2 block h-[7px] w-[7px] -translate-x-1/2 rounded-full bg-[var(--ok)]"
                  style={{ top: p.y - 3.5 }}
                />
              </div>
            ) : (
              <div key={p.round.id} />
            ),
          )}
        </div>
      </div>
      <div
        className="grid text-[11px] text-[var(--fg-muted)]"
        style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}
      >
        {shown.map((r) => (
          <button
            key={r.id}
            type="button"
            onClick={(e) => {
              stop(e);
              goRound(r.id);
            }}
            className="group flex flex-col items-center leading-tight hover:text-[var(--ink)] focus-visible:text-[var(--ink)] focus-visible:underline focus-visible:outline-none"
          >
            <span className="text-[var(--ink)] group-hover:underline">
              Round #{r.round_number}
            </span>
            {r.status === "completed" ? (
              <span className="text-[10px] text-[var(--fg-subtle)]">
                {formatDate(r.completed_at ?? r.started_at ?? null)}
              </span>
            ) : (
              <span className="flex items-center gap-1 text-[10px] text-[var(--err)]">
                <span className="pulse-dot inline-block h-[5px] w-[5px] rounded-full bg-[var(--err)]" />
                {r.status === "running"
                  ? "Live"
                  : r.status === "pending"
                    ? "Pending"
                    : r.status}
              </span>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}

export function RankedCard({
  league,
  player,
  membership,
}: {
  league: LeaguePublic;
  player: PlayerResponse;
  membership: LeaguePolicyMembershipPublic;
  ladder: DivisionLadderEntryPublic[] | undefined;
}) {
  const { goDivision } = useNavigate();
  const leaderboard = useDivisionLeaderboard(membership.division.id, {
    includeRecentRounds: 3,
  });
  const championName = membership.policy_version.policy.name;

  const entries = leaderboard.data ?? [];
  const myIdx = entries.findIndex((e) => e.player_id === player.id);
  const myEntry = myIdx >= 0 ? entries[myIdx] : null;
  const rank = myIdx >= 0 ? myIdx + 1 : null;
  const totalRanked = entries.length;

  return (
    <CardShell onClick={() => goDivision(membership.division.id)} className="">
      <LeagueEyebrowLink league={league} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[16px] leading-none font-semibold text-[var(--ink)]">
            {championName}
          </span>
          <button
            type="button"
            onClick={(e) => {
              stop(e);
              goDivision(membership.division.id);
            }}
            className="inline-flex rounded-[3px] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
          >
            <Chip tone={divisionChipTone(membership.division.name)}>
              {membership.division.name}
            </Chip>
          </button>
        </div>
        <div className="font-mono text-[13px] text-[var(--ink)]">
          {rank != null
            ? `# ${rank} / ${totalRanked}`
            : leaderboard.loading
              ? "—"
              : totalRanked > 0
                ? "Awaiting first round"
                : "No rounds yet"}
        </div>
      </div>
      <RoundsStrip
        // TODO: LeaderboardEntryPublic doesn't include recent_rounds in the
        // generated types yet. Remove this cast once the v2 schema is updated.
        rounds={
          (
            myEntry as unknown as {
              recent_rounds?: LeaderboardRecentRoundPublic[];
            }
          )?.recent_rounds ?? []
        }
        totalRanked={totalRanked}
      />
    </CardShell>
  );
}

export function SubmitCard({
  league,
  ladder,
  onSubmitted,
}: {
  league: LeaguePublic;
  ladder: DivisionLadderEntryPublic[] | undefined;
  onSubmitted: () => void;
}) {
  return (
    <CardShell className="">
      <LeagueEyebrowLink league={league} />
      <div onClick={stop}>
        <SubmitPolicyForm
          leagueId={league.id}
          onDone={onSubmitted}
          title="Submit to League"
          variant="inline"
          instanceId={`you-submit-${league.id}`}
        />
      </div>
      <DivisionLadder ladder={ladder} />
    </CardShell>
  );
}
