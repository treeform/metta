const STATUS_CLASSES: Record<string, string> = {
  pending: "bg-ink-gold/10 text-ink-gold",
  running: "bg-accent-soft text-accent-strong",
  completed: "bg-ink-sage/10 text-ink-sage",
  placed: "bg-ink-sage/10 text-ink-sage",
  active: "bg-accent-soft text-accent-strong",
  claimed: "bg-accent-soft text-accent-strong",
  rejected: "bg-ink-terracotta/10 text-ink-terracotta",
  failed: "bg-ink-terracotta/10 text-ink-terracotta",
};

const FALLBACK = "bg-surface-alt text-foreground-muted";

export function StatusTag({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase ${STATUS_CLASSES[status] ?? FALLBACK}`}
    >
      {status}
    </span>
  );
}
