import clsx from "clsx";
import { FC } from "react";

import { JobStatus } from "@observatory/lib/repo";

export const StatusBadge: FC<{ status: JobStatus }> = ({ status }) => {
  const colors: Record<JobStatus, string> = {
    pending: "bg-surface-alt text-foreground-muted",
    dispatched: "bg-ink-navy/10 text-ink-navy",
    running: "bg-ink-gold/10 text-ink-gold",
    completed: "bg-ink-sage/10 text-ink-sage",
    failed: "bg-ink-terracotta/10 text-ink-terracotta",
  };
  return (
    <span
      className={clsx("rounded px-2 py-1 text-xs font-medium", colors[status])}
    >
      {status}
    </span>
  );
};
