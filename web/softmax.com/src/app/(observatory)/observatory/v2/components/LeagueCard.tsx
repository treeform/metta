"use client";

import clsx from "clsx";
import { useState } from "react";

import type {
  DivisionPublic,
  LeaguePublic,
  LeaderboardEntryPublic,
} from "@observatory/lib/api";

import { useDivisionLeaderboard } from "../hooks/useDivisionLeaderboard";
import { Btn, Eyebrow } from "./primitives";
import { SubmitPolicyForm } from "./SubmitPolicyForm";

function tierClass(index: number, total: number) {
  if (total <= 1) return "ladder-neutral";
  if (index === 0) return "ladder-bronze";
  if (index === total - 1) return "ladder-gold";
  if (index === Math.floor((total - 1) / 2)) return "ladder-silver";
  return "ladder-neutral";
}

function leaderboardName(entry: LeaderboardEntryPublic) {
  return (
    entry.player_name ??
    entry.policy_label ??
    entry.player_id?.slice(0, 8) ??
    "Unranked"
  );
}

export function DivisionLadderCard({
  division,
  index,
  total,
  onOpenDivision,
}: {
  division: DivisionPublic;
  index: number;
  total: number;
  onOpenDivision: (id: string) => void;
}) {
  const leaderboard = useDivisionLeaderboard(division.id, {
    groupBy: "player",
  });
  const entries = leaderboard.data?.slice(0, 3) ?? [];

  return (
    <div className="rounded-[4px] border border-[var(--border)] bg-[var(--bg)] px-3 py-2">
      <button
        type="button"
        onClick={() => onOpenDivision(division.id)}
        className="flex w-full items-center justify-between gap-3 text-left focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
      >
        <span className="min-w-0">
          <span
            className={clsx(
              "eyebrow block truncate text-[10px]",
              tierClass(index, total),
            )}
          >
            {division.name} Division
          </span>
          {division.description ? (
            <span className="mt-0.5 line-clamp-2 block text-[12px] text-[var(--text-muted)] italic">
              {division.description}
            </span>
          ) : null}
        </span>
        <span className="shrink-0 font-mono text-[11px] text-[var(--fg-subtle)]">
          L{division.level}
        </span>
      </button>

      <div className="mt-2 border-t border-[var(--border)] pt-2">
        {leaderboard.loading ? (
          <div className="text-[11px] text-[var(--fg-muted)] italic">
            Loading ladder...
          </div>
        ) : entries.length === 0 ? (
          <div className="text-[11px] text-[var(--fg-muted)] italic">
            No completed rounds yet.
          </div>
        ) : (
          <ol className="space-y-1">
            {entries.map((entry, entryIndex) => (
              <li
                key={entry.player_id ?? entry.policy_version_id ?? entryIndex}
                className="grid grid-cols-[28px_minmax(0,1fr)_auto] items-center gap-2 text-[12px]"
              >
                <span className="font-mono text-[11px] text-[var(--fg-muted)]">
                  #{entryIndex + 1}
                </span>
                <span className="truncate font-medium text-[var(--ink)]">
                  {leaderboardName(entry)}
                </span>
                <span className="font-mono text-[11px] text-[var(--fg-muted)]">
                  {entry.avg_score.toFixed(1)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}

export function LeagueCard({
  league,
  divisions,
  onOpenLeague,
  onOpenDivision,
  onSubmitted,
}: {
  league: LeaguePublic;
  divisions: DivisionPublic[];
  onOpenLeague: () => void;
  onOpenDivision: (id: string) => void;
  onSubmitted: () => void;
}) {
  const [submitOpen, setSubmitOpen] = useState(false);

  return (
    <article className="card flex flex-col gap-4 p-5 transition-colors hover:border-[var(--border-strong)]">
      <div className="flex items-baseline justify-between gap-3">
        <button
          type="button"
          onClick={onOpenLeague}
          className="min-w-0 text-left text-[22px] leading-tight text-[var(--ink)] hover:underline focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
        >
          {league.name}
        </button>
        <span className="text-[11px] text-[var(--fg-muted)]">
          {league.mod.name}
        </span>
      </div>

      {league.description ? (
        <p className="text-[13px] text-[var(--text-muted)] italic">
          {league.description}
        </p>
      ) : null}

      {divisions.length === 0 ? (
        <div className="text-[12px] text-[var(--text-muted)] italic">
          No divisions yet.
        </div>
      ) : (
        <div className="space-y-2">
          <Eyebrow>Divisions</Eyebrow>
          {divisions.map((d, idx) => (
            <DivisionLadderCard
              key={d.id}
              division={d}
              index={idx}
              total={divisions.length}
              onOpenDivision={onOpenDivision}
            />
          ))}
        </div>
      )}

      <div className="mt-auto flex items-center justify-between gap-3 border-t border-[var(--border)] pt-3">
        <button
          type="button"
          onClick={onOpenLeague}
          className="text-[12px] font-semibold text-[var(--accent-strong)] hover:underline focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
        >
          View League
        </button>
        <Btn
          tone="secondary"
          size="sm"
          onClick={() => setSubmitOpen((open) => !open)}
        >
          {submitOpen ? "Close Submit" : "Submit to League"}
        </Btn>
      </div>

      {submitOpen ? (
        <div className="border-t border-[var(--border)] pt-3">
          <SubmitPolicyForm
            leagueId={league.id}
            onDone={onSubmitted}
            title="Submit to League"
            variant="inline"
            instanceId={`league-submit-${league.id}`}
          />
        </div>
      ) : null}
    </article>
  );
}
