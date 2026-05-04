"use client";

import type { DivisionPublic, LeaguePublic } from "@observatory/lib/api";

import { Eyebrow } from "./primitives";
import { UnifiedLeaderboard } from "./UnifiedLeaderboard";

export function LeagueCard({
  league,
  divisions,
  onOpenLeague,
  onOpenDivision,
}: {
  league: LeaguePublic;
  divisions: DivisionPublic[];
  onOpenLeague: () => void;
  onOpenDivision: (id: string) => void;
}) {
  return (
    <article className="flex flex-col gap-4 border-b border-[var(--border)] pt-5 pb-5 first:pt-0">
      <div className="flex items-baseline justify-between gap-3">
        <button
          type="button"
          onClick={onOpenLeague}
          className="min-w-0 text-left text-[22px] leading-tight text-[var(--ink)] hover:underline focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
        >
          {league.name}
        </button>
        <span className="shrink-0 text-[11px] text-[var(--fg-muted)]">
          {league.mod.name}
        </span>
      </div>

      {league.description ? (
        <p className="text-[13px] text-[var(--text-muted)] italic">
          {league.description}
        </p>
      ) : null}

      <div className="grid grid-cols-[1fr_180px] gap-4">
        <div className="min-w-0">
          <UnifiedLeaderboard divisions={divisions} compact maxRows={8} />
        </div>

        {divisions.length > 0 ? (
          <aside className="space-y-0.5 border-l border-[var(--border)] pl-4">
            <Eyebrow>Divisions</Eyebrow>
            {divisions.map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => onOpenDivision(d.id)}
                className="group flex w-full items-center justify-between gap-2 border-b border-[rgba(0,0,0,0.06)] py-1.5 text-left text-[13px] transition-colors last:border-0"
              >
                <span className="truncate font-semibold text-[var(--accent-strong)] group-hover:underline">
                  {d.name}
                </span>
                <span className="shrink-0 text-[11px] text-[var(--fg-muted)]">
                  &rarr;
                </span>
              </button>
            ))}
          </aside>
        ) : (
          <aside className="border-l border-[var(--border)] pl-4 text-[12px] text-[var(--text-muted)] italic">
            No divisions yet.
          </aside>
        )}
      </div>

      <div className="mt-auto border-t border-[var(--border)] pt-3">
        <button
          type="button"
          onClick={onOpenLeague}
          className="text-[12px] font-semibold text-[var(--accent-strong)] hover:underline focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
        >
          View League &rarr;
        </button>
      </div>
    </article>
  );
}
