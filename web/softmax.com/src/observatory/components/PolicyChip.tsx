import type { Chip, ChipTone } from "@observatory/lib/chips";

const toneClasses: Record<ChipTone, string> = {
  positive:
    "bg-ink-sage/10 text-ink-sage dark:bg-ink-sage/15 dark:text-ink-sage",
  warning: "bg-ink-terracotta/10 text-ink-terracotta",
  neutral: "bg-surface-alt text-foreground-muted",
};

export function PolicyChip({ chip }: { chip: Chip }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase ${toneClasses[chip.tone]}`}
    >
      {chip.label}
    </span>
  );
}

export function PolicyChips({ chips }: { chips: Chip[] }) {
  if (chips.length === 0) return null;
  return (
    <span className="inline-flex items-center gap-1">
      {chips.map((chip) => (
        <PolicyChip key={chip.type} chip={chip} />
      ))}
    </span>
  );
}
