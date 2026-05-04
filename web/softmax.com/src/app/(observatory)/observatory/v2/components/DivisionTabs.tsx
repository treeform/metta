"use client";

import clsx from "clsx";

import type { DivisionPublic } from "@observatory/lib/api";

export function DivisionTabs({
  divisions,
  selectedId,
  onSelect,
}: {
  divisions: DivisionPublic[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (divisions.length === 0) return null;

  return (
    <div className="flex gap-1 border-b border-[var(--border)] text-[12px]">
      {divisions.map((d) => (
        <button
          key={d.id}
          type="button"
          onClick={() => onSelect(d.id)}
          className={clsx(
            "px-3 py-1.5 font-semibold tracking-[0.04em] transition-colors",
            selectedId === d.id
              ? "border-b-2 border-[var(--ink)] text-[var(--ink)]"
              : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
          )}
        >
          {d.name}
        </button>
      ))}
    </div>
  );
}
