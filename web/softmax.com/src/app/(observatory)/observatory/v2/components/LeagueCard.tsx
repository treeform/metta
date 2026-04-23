"use client";

import clsx from "clsx";
import type { MouseEvent } from "react";

import type { DivisionPublic, LeaguePublic } from "@observatory/lib/api";

function tierClass(index: number, total: number) {
  if (total <= 1) return "ladder-neutral";
  if (index === 0) return "ladder-bronze";
  if (index === total - 1) return "ladder-gold";
  if (index === Math.floor((total - 1) / 2)) return "ladder-silver";
  return "ladder-neutral";
}

function stop(e: MouseEvent) {
  e.stopPropagation();
}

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
    <button
      type="button"
      onClick={onOpenLeague}
      className="card group flex flex-col gap-4 p-5 text-left transition-colors hover:border-[var(--border-strong)]"
    >
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[22px] leading-tight text-[var(--ink)] group-hover:underline">
          {league.name}
        </span>
        <span className="text-[11px] text-[var(--fg-muted)]">
          {league.mod.name}
        </span>
      </div>

      {divisions.length === 0 ? (
        <div className="text-[12px] text-[var(--text-muted)] italic">
          No divisions yet.
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px]">
          {divisions.map((d, idx) => (
            <span key={d.id} className="inline-flex items-center gap-2">
              <button
                type="button"
                onClick={(e) => {
                  stop(e);
                  onOpenDivision(d.id);
                }}
                className={clsx(
                  "eyebrow rounded-[3px] px-1 py-0.5 text-[10px] hover:bg-[var(--accent-soft)]",
                  tierClass(idx, divisions.length),
                )}
              >
                {d.name} Division
              </button>
              {idx < divisions.length - 1 ? (
                <span className="text-[var(--fg-subtle)]">▸</span>
              ) : null}
            </span>
          ))}
        </div>
      )}
    </button>
  );
}
