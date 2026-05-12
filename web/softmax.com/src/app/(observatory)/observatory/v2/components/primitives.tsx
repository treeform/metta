"use client";

import clsx from "clsx";
import type { ReactNode, MouseEventHandler } from "react";

export type NavIconName =
  | "you"
  | "overview"
  | "events"
  | "worlds"
  | "games"
  | "leagues"
  | "divisions"
  | "rounds"
  | "xp"
  | "map";

const NAV_ICON_PATHS: Record<NavIconName, ReactNode> = {
  you: (
    <>
      <circle cx="8" cy="5.5" r="2.5" />
      <path d="M3 13.5c.8-2.4 2.8-3.6 5-3.6s4.2 1.2 5 3.6" />
    </>
  ),
  overview: (
    <>
      <rect x="2.5" y="2.5" width="4" height="4" rx="0.5" />
      <rect x="9.5" y="2.5" width="4" height="4" rx="0.5" />
      <rect x="2.5" y="9.5" width="4" height="4" rx="0.5" />
      <rect x="9.5" y="9.5" width="4" height="4" rx="0.5" />
    </>
  ),
  events: (
    <>
      <path d="M3 2.5h10v11H3z" />
      <path d="M5 5h6M5 7.5h6M5 10h3.5" />
    </>
  ),
  worlds: (
    <>
      <circle cx="8" cy="8" r="5.5" />
      <path d="M2.5 8h11M8 2.5c1.4 1.5 2.1 3.3 2.1 5.5S9.4 12 8 13.5M8 2.5C6.6 4 5.9 5.8 5.9 8s.7 4 2.1 5.5" />
    </>
  ),
  games: (
    <>
      <polygon points="8,2 13.5,5 13.5,11 8,14 2.5,11 2.5,5" />
      <path d="M8 2v12 M2.5 5l11 6 M13.5 5l-11 6" strokeWidth="1" />
    </>
  ),
  leagues: (
    <>
      <path d="M4 3h8l-.5 3.5a3.5 3.5 0 01-7 0z" />
      <path d="M6.5 10.5v2M9.5 10.5v2M5 13h6" />
      <path
        d="M12 4h1.5a1 1 0 010 2h-1.2M4 4H2.5a1 1 0 000 2h1.2"
        strokeWidth="1"
      />
    </>
  ),
  divisions: (
    <>
      <rect x="2.5" y="3" width="11" height="2" rx=".5" />
      <rect x="3.5" y="6.5" width="9" height="2" rx=".5" />
      <rect x="4.5" y="10" width="7" height="2" rx=".5" />
    </>
  ),
  rounds: (
    <>
      <circle cx="8" cy="8" r="5.5" />
      <path d="M6 6l4 2-4 2z" fill="currentColor" stroke="none" />
    </>
  ),
  xp: (
    <>
      <path d="M3.5 7l3-3 3 3M6.5 4v9" />
      <path d="M9.5 13l3-3M12.5 10h-3v3" strokeWidth="1.2" />
    </>
  ),
  map: (
    <>
      <path d="M2 4l4-1.5 4 1.5 4-1.5v9L10 13l-4-1.5L2 13z" />
      <path d="M6 2.5v9M10 4v9" />
    </>
  ),
};

export function NavIcon({ name }: { name: NavIconName }) {
  return (
    <svg
      width={14}
      height={14}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {NAV_ICON_PATHS[name]}
    </svg>
  );
}

export function Eyebrow({
  children,
  className,
  tone = "default",
}: {
  children: ReactNode;
  className?: string;
  tone?: "default" | "lo" | "accent";
}) {
  return (
    <div
      className={clsx(
        "eyebrow",
        tone === "lo" &&
          "text-[color-mix(in_srgb,var(--cta-foreground)_70%,transparent)]",
        tone === "accent" && "text-[var(--accent-strong)]",
        className,
      )}
    >
      {children}
    </div>
  );
}

export type ChipTone =
  | "ok"
  | "warn"
  | "err"
  | "info"
  | "muted"
  | "bronze"
  | "silver"
  | "gold";

export function Chip({
  children,
  tone = "muted",
  className,
}: {
  children: ReactNode;
  tone?: ChipTone;
  className?: string;
}) {
  const cls = {
    ok: "chip-ok",
    warn: "chip-warn",
    err: "chip-err",
    info: "chip-info",
    muted: "chip-muted",
    bronze: "chip-bronze",
    silver: "chip-silver",
    gold: "chip-gold",
  }[tone];
  return <span className={clsx("chip", cls, className)}>{children}</span>;
}

const STATUS_COLORS: Record<string, string> = {
  running: "var(--ink-gold)",
  completed: "var(--ink-sage)",
  pending: "var(--ink-gold)",
  ready: "var(--accent)",
  uploaded: "var(--accent)",
  published: "var(--ink-sage)",
  placed: "var(--ink-sage)",
  failed: "var(--ink-terracotta)",
  rejected: "var(--ink-terracotta)",
  active: "var(--accent-strong)",
  queued: "var(--fg-muted)",
  claimed: "var(--accent)",
  cancelled: "var(--fg-muted)",
};

export function StatusDot({ status }: { status: string }) {
  const color = STATUS_COLORS[status] ?? "var(--fg-muted)";
  const pulse = status === "running" || status === "pending";
  return (
    <span
      className="relative inline-flex items-center justify-center"
      style={{ width: 10, height: 10 }}
    >
      {pulse ? (
        <span
          className="pulse-dot absolute inset-0 rounded-full"
          style={{ background: color, opacity: 0.4 }}
        />
      ) : null}
      <span className="ticker-dot" style={{ background: color }} />
    </span>
  );
}

export function toneForStatus(status: string): ChipTone {
  if (status === "running" || status === "pending") return "warn";
  if (status === "failed" || status === "rejected" || status === "cancelled")
    return "err";
  if (status === "completed" || status === "placed") return "ok";
  if (status === "queued" || status === "claimed" || status === "active")
    return "info";
  return "muted";
}

export function ChampionBadge({ className }: { className?: string }) {
  return <span className={clsx("champion-badge", className)}>Champion</span>;
}

export type BtnTone =
  | "primary"
  | "secondary"
  | "tertiary"
  | "ghost"
  | "invert"
  | "invertOutline";

const BTN_TONES: Record<BtnTone, string> = {
  primary:
    "bg-[var(--cta)] text-[var(--cta-foreground)] hover:bg-[var(--cta-hover)] border border-[var(--ink-deep)]",
  secondary:
    "bg-[var(--surface)] text-[var(--ink)] hover:bg-[var(--surface-alt)] border border-[var(--border-strong)]",
  tertiary:
    "bg-transparent text-[var(--ink)] hover:bg-[var(--surface-alt)] border border-transparent",
  ghost:
    "bg-transparent text-[var(--fg-muted)] hover:text-[var(--ink)] border border-transparent",
  invert:
    "bg-[var(--cta-foreground)] text-[var(--ink)] hover:opacity-90 border border-[var(--cta-foreground)]",
  invertOutline:
    "bg-transparent text-[var(--cta-foreground)] hover:bg-[rgba(255,255,255,0.12)] border border-[rgba(255,255,255,0.35)]",
};

const BTN_SIZES = {
  sm: "text-[11.5px] px-3 py-1.5 tracking-[0.04em]",
  md: "text-[12.5px] px-4 py-2 tracking-[0.04em]",
  lg: "text-[13px] px-5 py-3 tracking-[0.04em]",
} as const;

export function Btn({
  children,
  tone = "primary",
  size = "md",
  onClick,
  type,
  disabled,
  className,
  iconLeft,
}: {
  children: ReactNode;
  tone?: BtnTone;
  size?: keyof typeof BTN_SIZES;
  onClick?: MouseEventHandler<HTMLButtonElement>;
  type?: "button" | "submit" | "reset";
  disabled?: boolean;
  className?: string;
  iconLeft?: ReactNode;
}) {
  return (
    <button
      type={type ?? "button"}
      onClick={onClick}
      disabled={disabled}
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-[3px] font-semibold transition-colors focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:ring-offset-1 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40",
        BTN_SIZES[size],
        BTN_TONES[tone],
        className,
      )}
    >
      {iconLeft}
      {children}
    </button>
  );
}

export function Medal({ rank }: { rank: number }) {
  const isTop3 = rank <= 3;
  const cls =
    rank === 1
      ? "medal-gold"
      : rank === 2
        ? "medal-silver"
        : rank === 3
          ? "medal-bronze"
          : "medal-plain";
  return (
    <span className={clsx("medal", cls)} style={{ fontSize: isTop3 ? 11 : 12 }}>
      {rank}
    </span>
  );
}

export function ScoreBar({
  value,
  max,
  color = "var(--accent-strong)",
}: {
  value: number;
  max: number;
  color?: string;
}) {
  const pct = Math.max(0, Math.min(1, max ? value / max : 0));
  return (
    <div className="bar h-[6px] w-full overflow-hidden rounded-sm">
      <span
        className="block h-full"
        style={{ width: `${pct * 100}%`, background: color }}
      />
    </div>
  );
}

export function Trend({ value }: { value: number }) {
  if (value === 0)
    return (
      <span className="font-mono text-[11px] text-[var(--fg-subtle)]">—</span>
    );
  if (value > 0)
    return (
      <span className="font-mono text-[11px] text-[var(--streak)]">
        ▲ {value}
      </span>
    );
  return (
    <span className="font-mono text-[11px] text-[var(--breaking)]">
      ▼ {Math.abs(value)}
    </span>
  );
}

export function KV({
  k,
  v,
  mono,
}: {
  k: ReactNode;
  v: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="flex items-baseline gap-3">
      <div className="eyebrow w-[112px] shrink-0 text-[var(--fg-muted)]">
        {k}
      </div>
      <div className={clsx("text-[13px]", mono && "font-mono text-[12px]")}>
        {v}
      </div>
    </div>
  );
}

export function PageTitle({
  eyebrow,
  title,
  subtitle,
  right,
}: {
  eyebrow?: ReactNode;
  title: ReactNode;
  subtitle?: ReactNode;
  right?: ReactNode;
}) {
  return (
    <div className="flex items-end justify-between gap-4 border-b border-[var(--border)] pb-5">
      <div>
        {eyebrow ? <Eyebrow>{eyebrow}</Eyebrow> : null}
        <h1 className="mt-1 text-[42px] leading-tight font-[var(--font-serif)] font-semibold text-[var(--ink)]">
          {title}
        </h1>
        {subtitle ? (
          <p className="mt-0.5 max-w-[820px] text-[13px] text-[var(--text-muted)] italic">
            {subtitle}
          </p>
        ) : null}
      </div>
      {right}
    </div>
  );
}

export type DataTableColumn<T> = {
  label: ReactNode;
  w?: string;
  align?: "left" | "right";
  render: (row: T) => ReactNode;
};

export function DataTable<T>({
  cols,
  rows,
  onRowClick,
  mine,
  getKey,
  emptyMessage = "No rows.",
}: {
  cols: DataTableColumn<T>[];
  rows: T[];
  onRowClick?: (row: T) => void;
  mine?: (row: T) => boolean;
  getKey: (row: T, index: number) => string;
  emptyMessage?: string;
}) {
  const template = cols.map((c) => c.w ?? "1fr").join(" ");
  return (
    <div className="card overflow-hidden">
      <div
        className="eyebrow grid gap-3 border-b border-[var(--border)] bg-[var(--surface-alt)] px-5 py-2.5 text-[10.5px] text-[var(--fg-muted)]"
        style={{ gridTemplateColumns: template }}
      >
        {cols.map((c, i) => (
          <div key={i} className={c.align === "right" ? "text-right" : ""}>
            {c.label}
          </div>
        ))}
      </div>
      {rows.length === 0 ? (
        <div className="px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          {emptyMessage}
        </div>
      ) : (
        rows.map((r, i) => (
          <div
            key={getKey(r, i)}
            onClick={onRowClick ? () => onRowClick(r) : undefined}
            className={clsx(
              "grid items-center gap-3 border-b border-[var(--border)] px-5 py-3 last:border-0",
              onRowClick && "row cursor-pointer",
              mine && mine(r) && "row-mine",
            )}
            style={{ gridTemplateColumns: template }}
          >
            {cols.map((c, j) => (
              <div key={j} className={c.align === "right" ? "text-right" : ""}>
                {c.render(r)}
              </div>
            ))}
          </div>
        ))
      )}
    </div>
  );
}

export function Skeleton({
  className,
  w,
  h = 14,
}: {
  className?: string;
  w?: number | string;
  h?: number | string;
}) {
  return (
    <div
      className={clsx(
        "animate-pulse rounded bg-[var(--surface-alt)]",
        className,
      )}
      style={{
        width: typeof w === "number" ? `${w}px` : w,
        height: typeof h === "number" ? `${h}px` : h,
      }}
    />
  );
}

export function SkeletonRows({ count = 5 }: { count?: number }) {
  return (
    <div className="space-y-3 py-2">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="flex items-center gap-3.5">
          <Skeleton w={24} h={13} />
          <Skeleton h={14} className="flex-1" />
          <Skeleton w={48} h={14} />
        </div>
      ))}
    </div>
  );
}

export function SerifHeading({
  level = 2,
  size = 22,
  children,
  className,
}: {
  level?: 1 | 2 | 3;
  size?: number;
  children: ReactNode;
  className?: string;
}) {
  const Tag = `h${level}` as unknown as "h1" | "h2" | "h3";
  return (
    <Tag
      className={clsx("text-[var(--ink)]", className)}
      style={{ fontSize: `${size}px` }}
    >
      {children}
    </Tag>
  );
}
