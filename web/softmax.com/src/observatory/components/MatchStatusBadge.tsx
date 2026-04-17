"use client";
import { FC } from "react";

export const MatchStatusBadge: FC<{ status: string }> = ({ status }) => {
  const colors: Record<string, string> = {
    pending: "bg-surface-alt text-foreground-muted",
    scheduled: "bg-ink-navy/10 text-ink-navy",
    running: "bg-ink-gold/10 text-ink-gold",
    completed: "bg-ink-sage/10 text-ink-sage",
    failed: "bg-ink-terracotta/10 text-ink-terracotta",
  };
  return (
    <span
      className={`rounded px-2 py-1 text-xs font-medium ${colors[status] || "bg-surface-alt text-foreground-muted"}`}
    >
      {status}
    </span>
  );
};
