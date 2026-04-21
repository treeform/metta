"use client";

import clsx from "clsx";
import { CSSProperties, ReactNode } from "react";

import { TD, TR } from "@observatory/components/Table";

export const V2_SHELL_STYLE = {
  "--bg": "#fffdf4",
  "--surface": "#fffaf0",
  "--surface-alt": "#f6f1e7",
  "--fg": "#000000",
  "--fg-muted": "#555555",
  "--fg-subtle": "#999999",
  "--border": "#e4dac8",
  "--border-strong": "#d8c2a1",
  "--border-subtle": "#ede3d2",
  "--accent": "#859ebe",
  "--accent-strong": "#0e2758",
  "--accent-soft": "rgba(133, 158, 190, 0.14)",
  "--cta": "#0e2758",
  "--cta-hover": "#859ebe",
  "--cta-foreground": "#fffdf4",
  "--foreground": "#000000",
  "--text-muted": "#999999",
  "--streak": "#6e8050",
  "--breaking": "#b36e4e",
  "--exclusive": "#8f5b3f",
  "--font-serif": "'Merriweather', Georgia, serif",
  "--font-sans":
    "'Merriweather Sans', -apple-system, BlinkMacSystemFont, sans-serif",
  colorScheme: "light",
} as CSSProperties;

export const TAG_COLORS: Record<string, string> = {
  pending: "bg-[rgba(217,119,6,0.1)] text-[#8f5b3f]",
  running: "bg-[rgba(133,158,190,0.16)] text-[#0e2758]",
  completed: "bg-[rgba(110,128,80,0.14)] text-[#6e8050]",
  placed: "bg-[rgba(110,128,80,0.14)] text-[#6e8050]",
  rejected: "bg-[rgba(179,110,78,0.14)] text-[#b36e4e]",
  failed: "bg-[rgba(179,110,78,0.14)] text-[#b36e4e]",
  active: "bg-[rgba(14,39,88,0.08)] text-[#0e2758]",
  claimed: "bg-[rgba(133,158,190,0.16)] text-[#0e2758]",
};

export function titleize(value: string): string {
  return value
    .split("_")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : part))
    .join(" ");
}

export async function parseResponse<T>(response: Response): Promise<T> {
  if (response.ok) {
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
  const response = await fetch(`/api/observatory${path}`, {
    cache: "no-store",
  });
  return parseResponse<T>(response);
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`/api/observatory${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseResponse<T>(response);
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`/api/observatory${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseResponse<T>(response);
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
  return new Date(value).toLocaleString();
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
