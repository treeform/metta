"use client";

import type { LeaguePublic } from "@observatory/lib/api";

const LABELS: Record<string, string> = {
  manual: "Manual placement",
  auto: "Auto placement into lowest division",
};

export function CommissionerHint({ league }: { league: LeaguePublic | null }) {
  if (!league) return null;
  return (
    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2 text-[11px] text-[var(--fg-muted)]">
      <span className="font-medium">{league.commissioner_key}</span>
      <span className="ml-2">{LABELS[league.commissioner_key] ?? ""}</span>
    </div>
  );
}
