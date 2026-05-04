"use client";

import { useCallback, useState } from "react";

import type { DivisionPublic, LeaguePublic } from "@observatory/lib/api";

import { Chip } from "./primitives";
import { UnifiedLeaderboard } from "./UnifiedLeaderboard";

export function LeagueCard({
  league,
  divisions,
  onOpenLeague,
  onOpenDivision,
  gameColor,
  barColor,
}: {
  league: LeaguePublic;
  divisions: DivisionPublic[];
  onOpenLeague: () => void;
  onOpenDivision: (id: string) => void;
  gameColor?: string;
  barColor?: string;
}) {
  const [hovered, setHovered] = useState(false);
  const [isMine, setIsMine] = useState(false);
  const handleMineFound = useCallback((found: boolean) => setIsMine(found), []);
  const isDark =
    typeof document !== "undefined" &&
    document.documentElement.classList.contains("dark");

  const cardBg = !hovered
    ? undefined
    : gameColor
      ? `color-mix(in srgb, ${gameColor} ${isDark ? 7 : 3}%, var(--bg))`
      : "color-mix(in srgb, var(--surface-alt) 60%, var(--bg))";

  return (
    <article
      role="button"
      tabIndex={0}
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("a, button")) return;
        onOpenLeague();
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpenLeague();
        }
      }}
      className="flex cursor-pointer transition-colors"
      style={{
        borderLeft: barColor ? `2px solid ${barColor}` : undefined,
        backgroundColor: cardBg,
      }}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <div className="flex min-w-0 flex-1 flex-col gap-4 px-5 py-5">
        <div>
          <div className="flex items-baseline gap-2">
            <button
              type="button"
              onClick={onOpenLeague}
              className="min-w-0 text-left text-[22px] leading-tight font-[var(--font-serif)] text-[var(--ink)] hover:underline focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
            >
              {league.name}
            </button>
            {isMine && <Chip tone="info">You</Chip>}
          </div>
          {league.description ? (
            <p className="mt-1 text-[13px] text-[var(--fg-muted)] italic">
              {league.description}
            </p>
          ) : null}
        </div>

        <div
          className="transition-opacity duration-150"
          style={{ opacity: hovered ? 1 : 0.65 }}
        >
          {divisions.length > 0 && (
            <div className="mb-12">
              <h3 className="mb-3 text-[15px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
                Divisions
              </h3>
              <div className="flex flex-wrap gap-4">
                {divisions.map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => onOpenDivision(d.id)}
                    className="group flex items-baseline gap-2 border-b-2 border-[var(--border)] px-1 py-2 text-left transition-colors hover:border-[var(--accent-strong)]"
                  >
                    <span className="text-[14px] font-[var(--font-serif)] font-semibold text-[var(--ink)] group-hover:text-[var(--accent-strong)]">
                      {d.name}
                    </span>
                    <span className="text-[11px] text-[var(--fg-muted)]">
                      Level {d.level}
                      {d.description ? ` · ${d.description}` : ""}
                    </span>
                    <span className="ml-6 shrink-0 text-[12px] text-[var(--fg-muted)] transition-colors group-hover:text-[var(--accent-strong)]">
                      &rarr;
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="min-w-0">
            <h3 className="mb-3 text-[15px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Standings
            </h3>
            <UnifiedLeaderboard
              divisions={divisions}
              compact
              maxRows={8}
              onMineFound={handleMineFound}
            />
          </div>
        </div>
      </div>
    </article>
  );
}
