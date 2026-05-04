"use client";

import clsx from "clsx";

import type { GamePublic } from "@observatory/lib/api";

export function GameFilterBar({
  games,
  selectedGameId,
  onSelect,
}: {
  games: GamePublic[];
  selectedGameId: string | null;
  onSelect: (id: string | null) => void;
}) {
  if (games.length <= 1) return null;

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={() => onSelect(null)}
        className={clsx(
          "rounded-[3px] px-3 py-1.5 text-[11.5px] font-semibold tracking-[0.04em] transition-colors",
          selectedGameId === null
            ? "bg-[var(--ink)] text-[var(--cta-foreground)]"
            : "text-[var(--fg-muted)] hover:text-[var(--ink)]",
        )}
      >
        All
      </button>
      {games.map((g) => (
        <button
          key={g.id}
          type="button"
          onClick={() => onSelect(g.id)}
          className={clsx(
            "rounded-[3px] px-3 py-1.5 text-[11.5px] font-semibold tracking-[0.04em] transition-colors",
            selectedGameId === g.id
              ? "bg-[var(--ink)] text-[var(--cta-foreground)]"
              : "text-[var(--fg-muted)] hover:text-[var(--ink)]",
          )}
        >
          {g.name}
        </button>
      ))}
    </div>
  );
}
