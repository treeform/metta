"use client";

import clsx from "clsx";
import { ReactNode, useMemo } from "react";

import { TD, TR } from "@observatory/components/Table";
import type { CompetitionEventPublic, GamePublic } from "@observatory/lib/api";

import { clearInFlightGets, coalesceInFlightGet } from "./inflightRequests";

export const TAG_COLORS: Record<string, string> = {
  pending: "bg-[var(--amber-soft)] text-[var(--warn)]",
  submitted: "chip-info",
  running: "chip-info",
  completed: "bg-[var(--streak-soft)] text-[var(--ok)]",
  placed: "bg-[var(--streak-soft)] text-[var(--ok)]",
  rejected: "bg-[var(--amber-soft)] text-[var(--err)]",
  failed: "bg-[var(--amber-soft)] text-[var(--err)]",
  active: "chip-info",
  claimed: "chip-info",
};

export function titleize(value: string): string {
  return value
    .split("_")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : part))
    .join(" ");
}

export async function parseResponse<T>(response: Response): Promise<T> {
  if (response.ok) {
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  let detail = `${response.status} ${response.statusText}`;
  try {
    const body = await response.json();
    if (typeof body.detail === "string") {
      detail = body.detail;
    } else if (Array.isArray(body.detail)) {
      detail = body.detail
        .map((entry: unknown) => JSON.stringify(entry))
        .join(", ");
    } else if (typeof body.error === "string") {
      detail = body.error;
    }
  } catch {
    // Ignore JSON parse failures and fall back to the HTTP status line.
  }

  throw new Error(detail);
}

export async function apiGet<T>(path: string): Promise<T> {
  const url = `/api/observatory${path}`;
  return coalesceInFlightGet(url, async () => {
    const response = await fetch(url, { cache: "no-store" });
    return parseResponse<T>(response);
  });
}

async function apiMutation<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch(`/api/observatory${path}`, init);
  const result = await parseResponse<T>(response);
  clearInFlightGets();
  return result;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  return apiMutation<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function apiPostForm<T>(path: string, body: FormData): Promise<T> {
  return apiMutation<T>(path, {
    method: "POST",
    body,
  });
}

export async function apiDelete<T>(path: string): Promise<T> {
  return apiMutation<T>(path, {
    method: "DELETE",
  });
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return apiMutation<T>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function policyVersionDetailHref(policyVersionId: string): string {
  return `/observatory/v2#tab=my-players&detail=policy-version:${encodeURIComponent(
    policyVersionId,
  )}`;
}

export function StatusTag({ status }: { status: string }) {
  const colorClass =
    TAG_COLORS[status.toLowerCase()] ??
    "bg-[var(--surface-alt)] text-[var(--fg-muted)]";
  return (
    <span
      className={clsx(
        "inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-[0.08em] uppercase",
        "font-[var(--font-sans)]",
        colorClass,
      )}
    >
      {titleize(status)}
    </span>
  );
}

export function SectionHeader({ children }: { children: ReactNode }) {
  return (
    <h3 className="mb-2 text-[10px] font-[var(--font-sans)] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
      {children}
    </h3>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block space-y-1">
      <div className="text-[11px] font-[var(--font-sans)] font-semibold tracking-[0.04em] text-[var(--fg-muted)] uppercase">
        {label}
      </div>
      {children}
      {hint ? (
        <div className="text-[12px] font-[var(--font-serif)] text-[var(--text-muted)] italic">
          {hint}
        </div>
      ) : null}
    </label>
  );
}

export function EmptyTableRow({
  message,
  colSpan,
}: {
  message: string;
  colSpan: number;
}) {
  return (
    <TR>
      <TD colSpan={colSpan} className="text-sm text-[var(--text-muted)]">
        {message}
      </TD>
    </TR>
  );
}

export function toggleSetItem<T>(set: Set<T>, item: T): Set<T> {
  const next = new Set(set);
  if (next.has(item)) next.delete(item);
  else next.add(item);
  return next;
}

export const ICONS: Record<string, string> = {
  game: "◆",
  mod: "⬢",
  envConfig: "◈",
  league: "▥",
  division: "⇅",
  submission: "↗",
  entry: "◇",
  round: "⟳",
  pool: "▣",
  episode: "✦",
  player: "☺",
};

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, {
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

type RoundCompletedPayload = Extract<
  CompetitionEventPublic["payload"],
  { ranking_shifts: unknown[] }
>;

function roundCompletedPayload(
  event: CompetitionEventPublic,
): RoundCompletedPayload | null {
  return "ranking_shifts" in event.payload ? event.payload : null;
}

function noun(count: number, singular: string, plural: string): string {
  return count === 1 ? singular : plural;
}

function rankShiftSummary(
  shifts: RoundCompletedPayload["ranking_shifts"],
): string {
  if (shifts.length === 0) return "division rankings were unchanged";

  const newCount = shifts.filter((shift) => shift.previous_rank == null).length;
  const improvedCount = shifts.filter(
    (shift) => shift.rank_delta != null && shift.rank_delta > 0,
  ).length;
  const droppedCount = shifts.filter(
    (shift) => shift.rank_delta != null && shift.rank_delta < 0,
  ).length;
  const parts: string[] = [];
  if (newCount > 0) {
    parts.push(
      `${newCount} new ${noun(newCount, "ranked player", "ranked players")}`,
    );
  }
  if (improvedCount > 0) parts.push(`${improvedCount} moved up`);
  if (droppedCount > 0) parts.push(`${droppedCount} moved down`);
  return parts.join(", ");
}

export function formatCompetitionEventSummary(
  event: CompetitionEventPublic,
): string {
  const payload = roundCompletedPayload(event);
  if (payload === null) return event.summary;
  return `${payload.result_count} ${noun(payload.result_count, "player", "players")} scored; ${rankShiftSummary(payload.ranking_shifts)}.`;
}

export function formatOptional(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

export function IconLabel({
  icon,
  children,
}: {
  icon: string;
  children: ReactNode;
}) {
  return (
    <span className="inline-flex items-center gap-1">
      <span className="text-[var(--fg-muted)]">{icon}</span>
      {children}
    </span>
  );
}

export const GAME_COLORS = [
  "var(--game-1)",
  "var(--game-2)",
  "var(--game-3)",
  "var(--game-4)",
  "var(--game-5)",
];

export function useGameColorMap(games: GamePublic[]): Map<string, string> {
  return useMemo(() => {
    const sorted = [...games].sort((a, b) => a.name.localeCompare(b.name));
    const map = new Map<string, string>();
    sorted.forEach((g, i) =>
      map.set(g.id, GAME_COLORS[i % GAME_COLORS.length]),
    );
    return map;
  }, [games]);
}
