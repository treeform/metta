"use client";

import clsx from "clsx";
import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import type {
  LeaguePolicyMembershipPublic,
  LeaguePublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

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
import { Btn, Chip, Trend } from "./primitives";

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
          "relative flex flex-col gap-0.5 p-3 text-left transition-all focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none",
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
      className={clsx("relative flex flex-col gap-0.5 p-3", className)}
      style={style}
    >
      {children}
    </div>
  );
}

export function InPlacementsCard({
  league,
  submission,
  hideName,
}: {
  league: LeaguePublic;
  submission: LeagueSubmissionPublic;
  hideName?: boolean;
}) {
  const { goLeague } = useNavigate();
  const championName = submission.policy_version.label;
  return (
    <CardShell onClick={() => goLeague(league.id)}>
      <LeagueEyebrowLink league={league} />
      <div className="flex items-baseline justify-between gap-3">
        {!hideName && (
          <a
            href={`/observatory/policies/versions/${submission.policy_version.id}`}
            onClick={stop}
            className="text-[20px] leading-tight font-semibold text-[var(--ink)] hover:underline"
          >
            {championName}
          </a>
        )}
        <div className="flex items-center gap-2 text-[13px] text-[var(--fg-muted)] italic">
          <span className="pulse-dot inline-block h-[7px] w-[7px] rounded-full bg-[var(--err)]" />
          <span>In Placements</span>
        </div>
      </div>
      <div className="text-[11px] text-[var(--fg-subtle)]">
        Nominated {formatDate(submission.created_at)}
      </div>
    </CardShell>
  );
}

export function RankedCard({
  league,
  player,
  membership,
  hideName,
  displayLabel,
}: {
  league: LeaguePublic;
  player: PlayerResponse;
  membership: LeaguePolicyMembershipPublic;
  hideName?: boolean;
  displayLabel?: string;
}) {
  const { goDivision } = useNavigate();
  const leaderboard = useDivisionLeaderboard(membership.division.id, {
    includeRecentRounds: 3,
  });
  const championName = displayLabel ?? membership.policy_version.label;

  const entries = leaderboard.data ?? [];
  const myIdx = entries.findIndex((e) => e.player_id === player.id);
  const myEntry = myIdx >= 0 ? entries[myIdx] : null;
  const rank = myIdx >= 0 ? myIdx + 1 : null;
  const totalRanked = entries.length;

  const recentRounds: LeaderboardRecentRoundPublic[] = (
    (myEntry as unknown as { recent_rounds?: LeaderboardRecentRoundPublic[] })
      ?.recent_rounds ?? []
  )
    .slice()
    .sort((a, b) => a.round_number - b.round_number);

  const latestRank =
    recentRounds.length > 0 ? recentRounds[recentRounds.length - 1].rank : null;
  const prevRank =
    recentRounds.length > 1 ? recentRounds[recentRounds.length - 2].rank : null;
  const rankDelta =
    latestRank != null && prevRank != null ? prevRank - latestRank : null;

  return (
    <CardShell onClick={() => goDivision(membership.division.id)}>
      <div className="flex items-baseline justify-between gap-3">
        {!hideName && (
          <a
            href={`/observatory/policies/versions/${membership.policy_version.id}`}
            onClick={stop}
            className="text-[20px] leading-tight font-semibold text-[var(--ink)] hover:underline"
          >
            {championName}
          </a>
        )}
        {rank != null && myEntry ? (
          <span
            className="ml-auto text-[24px] font-[var(--font-serif)] font-semibold text-[var(--ink)]"
            style={{ fontVariantNumeric: "tabular-nums" }}
          >
            {myEntry.avg_score.toFixed(2)}
          </span>
        ) : null}
      </div>
      <div className="flex items-baseline justify-between gap-2">
        <LeagueEyebrowLink league={league} />
        {rank != null ? (
          <div
            className="flex shrink-0 items-baseline gap-1.5"
            style={{ fontVariantNumeric: "tabular-nums" }}
          >
            <span className="text-[13px] text-[var(--fg-muted)]">
              #{rank} of {totalRanked}
            </span>
            {rankDelta != null && rankDelta !== 0 && (
              <Trend value={rankDelta} />
            )}
          </div>
        ) : (
          <span className="shrink-0 text-right text-[13px] text-[var(--fg-muted)]">
            {leaderboard.loading
              ? "—"
              : totalRanked > 0
                ? "Awaiting first round"
                : "No rounds yet"}
          </span>
        )}
      </div>
      <button
        type="button"
        onClick={(e) => {
          stop(e);
          goDivision(membership.division.id);
        }}
        className="inline-flex self-start rounded-[3px] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
      >
        <Chip tone={divisionChipTone(membership.division.name)}>
          {membership.division.name}
        </Chip>
      </button>
    </CardShell>
  );
}

function PolicyPicker({
  policies,
  selectedId,
  disabled,
  onSelect,
}: {
  policies: V2PolicyVersionRow[];
  selectedId: string;
  disabled?: boolean;
  onSelect: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (event: globalThis.MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  const selected = policies.find((p) => p.policy_version_id === selectedId);
  const label = selected
    ? `${selected.policy_name}:v${selected.version}`
    : "Select policy";

  return (
    <div className="relative min-w-0 flex-1" ref={rootRef}>
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-8 w-full items-center justify-between gap-1 rounded-[4px] border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 text-[13px] text-[var(--ink)] hover:bg-[var(--surface-alt)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        style={{ fontFamily: "var(--font-mono)" }}
      >
        <span className="truncate">{label}</span>
        <span className="shrink-0 text-[var(--fg-subtle)]">▾</span>
      </button>
      {open && (
        <div className="absolute top-[calc(100%+4px)] left-0 z-30 max-h-[200px] w-full overflow-y-auto rounded-[4px] border border-[var(--border)] bg-[var(--surface)] shadow-lg">
          {policies.map((p) => {
            const active = p.policy_version_id === selectedId;
            return (
              <button
                key={p.policy_version_id}
                type="button"
                onClick={() => {
                  onSelect(p.policy_version_id);
                  setOpen(false);
                }}
                className={clsx(
                  "flex w-full items-center px-2.5 py-1.5 text-left text-[13px] hover:bg-[var(--surface-alt)]",
                  active
                    ? "font-semibold text-[var(--ink)]"
                    : "text-[var(--fg)]",
                )}
                style={{ fontFamily: "var(--font-mono)" }}
              >
                {p.policy_name}:v{p.version}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function SubmitCard({
  league,
  player,
  policies,
  onSubmitted,
}: {
  league: LeaguePublic;
  player: PlayerResponse;
  policies: V2PolicyVersionRow[];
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
          ? `Nominated ${choice.policy_name}:v${choice.version}`
          : "Nominated.",
      );
      onSubmitted();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <CardShell onClick={() => goLeague(league.id)}>
      <LeagueEyebrowLink league={league} />
      <div className="text-[15px] text-[var(--ink)]">
        {ownPolicies.length === 0
          ? "Upload a policy first to nominate"
          : "Nominate a champion"}
      </div>
      {ownPolicies.length === 0 ? (
        <div className="text-[12px] text-[var(--fg-muted)] italic">
          No policies yet for {player.name}. Upload one via the CLI.
        </div>
      ) : (
        <div className="flex items-center gap-2" onClick={stop}>
          <PolicyPicker
            policies={ownPolicies}
            selectedId={selectedId}
            disabled={submitting}
            onSelect={(id) => {
              setSelectedId(id);
              setError(null);
              setSuccessMessage(null);
            }}
          />
          <Btn
            tone="primary"
            size="sm"
            onClick={() => void handleSubmit()}
            disabled={submitting || !selectedId}
          >
            {submitting ? "Nominating…" : "Nominate"}
          </Btn>
        </div>
      )}
      {successMessage ? (
        <div className="text-[11px] text-[var(--streak)]">{successMessage}</div>
      ) : null}
      {error ? (
        <div className="text-[11px] text-[var(--err)]">{error}</div>
      ) : null}
    </CardShell>
  );
}
