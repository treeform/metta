"use client";

import clsx from "clsx";

type CoworldFilterItem = {
  id: string;
  name: string;
  color?: string;
};

export function CoworldFilterBar({
  coworlds,
  selectedCoworldId,
  onSelect,
}: {
  coworlds: CoworldFilterItem[];
  selectedCoworldId: string | null;
  onSelect: (id: string | null) => void;
}) {
  if (coworlds.length <= 1) return null;

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={() => onSelect(null)}
        className={clsx(
          "rounded-[3px] px-3 py-1.5 text-[11.5px] font-semibold tracking-[0.04em] transition-colors focus:outline-none",
          selectedCoworldId === null
            ? "text-[var(--cta-foreground)]"
            : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
        )}
        style={
          selectedCoworldId === null
            ? { backgroundColor: "var(--ink)" }
            : undefined
        }
      >
        All
      </button>
      {coworlds.map((coworld) => {
        const isSelected = selectedCoworldId === coworld.id;
        return (
          <button
            key={coworld.id}
            type="button"
            onClick={() => onSelect(coworld.id)}
            className={clsx(
              "flex items-center gap-1.5 rounded-[3px] px-3 py-1.5 text-[11.5px] font-semibold tracking-[0.04em] transition-colors focus:outline-none",
              isSelected
                ? "text-[var(--cta-foreground)]"
                : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
            style={
              isSelected
                ? { backgroundColor: coworld.color ?? "var(--ink)" }
                : undefined
            }
          >
            {coworld.color && (
              <span
                className="inline-block h-2.5 w-2.5 rounded-full"
                style={{
                  backgroundColor: isSelected
                    ? "var(--cta-foreground)"
                    : coworld.color,
                }}
              />
            )}
            {coworld.name}
          </button>
        );
      })}
    </div>
  );
}
