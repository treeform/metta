"use client";

import clsx from "clsx";
import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { useMemo, useState } from "react";

import type {
  LeaguePolicyMembershipPublic,
  LeaguePublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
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
import { apiPost, formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";
import { Btn, Chip } from "./primitives";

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
    groupBy: "player",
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
  player,
  policies,
  ladder,
  onSubmitted,
}: {
  league: LeaguePublic;
  player: PlayerResponse;
  policies: V2PolicyVersionRow[];
  ladder: DivisionLadderEntryPublic[] | undefined;
  onSubmitted: () => void;
}) {
  const { goLeague } = useNavigate();
  const ownPolicies = useMemo(
    () =>
      policies
        .filter((p) => p.player_id === player.id || p.player_id == null)
        .slice()
        .sort(
          (a, b) =>
            new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
        ),
    [policies, player.id],
  );
  const [selectedId, setSelectedId] = useState<string>(
    ownPolicies[0]?.policy_version_id ?? "",
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!selectedId) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiPost("/v2/league-submissions", {
        league_id: league.id,
        policy_version_id: selectedId,
        player_id: player.id,
      });
      const choice = ownPolicies.find(
        (p) => p.policy_version_id === selectedId,
      );
      setSuccessMessage(
        choice
          ? `Submitted ${choice.policy_name}:v${choice.version}`
          : "Submitted.",
      );
      onSubmitted();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <CardShell onClick={() => goLeague(league.id)} className="">
      <LeagueEyebrowLink league={league} />
      <div className="text-[15px] text-[var(--ink)]">
        Upload a policy first to submit.
      </div>
      {ownPolicies.length === 0 ? (
        <div className="text-[12px] text-[var(--fg-muted)] italic">
          No policies yet for {player.name}. Upload one via the CLI.
        </div>
      ) : (
        <div className="flex items-center gap-2" onClick={stop}>
          <select
            value={selectedId}
            onChange={(e) => {
              setSelectedId(e.target.value);
              setError(null);
              setSuccessMessage(null);
            }}
            disabled={submitting}
            className="min-w-0 flex-1 rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1.5 text-[13px] text-[var(--ink)] focus:border-[var(--accent-strong)] focus:outline-none"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            {ownPolicies.map((p) => (
              <option key={p.policy_version_id} value={p.policy_version_id}>
                {p.policy_name}:v{p.version}
              </option>
            ))}
          </select>
          <Btn
            tone="primary"
            size="sm"
            onClick={() => void handleSubmit()}
            disabled={submitting || !selectedId}
          >
            {submitting ? "Submitting…" : "Submit"}
          </Btn>
        </div>
      )}
      {successMessage ? (
        <div className="text-[11px] text-[var(--streak)]">{successMessage}</div>
      ) : null}
      {error ? (
        <div className="text-[11px] text-[var(--err)]">{error}</div>
      ) : null}
      <DivisionLadder ladder={ladder} />
    </CardShell>
  );
}
