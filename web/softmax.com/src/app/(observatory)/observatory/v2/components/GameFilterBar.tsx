"use client";

import clsx from "clsx";

import type { GamePublic } from "@observatory/lib/api";

export function GameFilterBar({
  games,
  selectedGameId,
  onSelect,
  gameColorMap,
}: {
  games: GamePublic[];
  selectedGameId: string | null;
  onSelect: (id: string | null) => void;
  gameColorMap?: Map<string, string>;
}) {
  if (games.length <= 1) return null;

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={() => onSelect(null)}
        className={clsx(
          "rounded-[3px] px-3 py-1.5 text-[11.5px] font-semibold tracking-[0.04em] transition-colors focus:outline-none",
          selectedGameId === null
            ? "text-[var(--cta-foreground)]"
            : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
        )}
        style={
          selectedGameId === null
            ? { backgroundColor: "var(--ink)" }
            : undefined
        }
      >
        All
      </button>
      {games.map((g) => {
        const color = gameColorMap?.get(g.id);
        const isSelected = selectedGameId === g.id;
        return (
          <button
            key={g.id}
            type="button"
            onClick={() => onSelect(g.id)}
            className={clsx(
              "flex items-center gap-1.5 rounded-[3px] px-3 py-1.5 text-[11.5px] font-semibold tracking-[0.04em] transition-colors focus:outline-none",
              isSelected
                ? "text-[var(--cta-foreground)]"
                : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
            style={
              isSelected
                ? { backgroundColor: color ?? "var(--ink)" }
                : undefined
            }
          >
            {color && (
              <span
                className="inline-block h-2.5 w-2.5 rounded-full"
                style={{
                  backgroundColor: isSelected ? "var(--cta-foreground)" : color,
                }}
              />
            )}
            {g.name}
          </button>
        );
      })}
    </div>
  );
}
