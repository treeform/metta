"use client";

import clsx from "clsx";

const SIZE_CLASSES = {
  sm: "h-8 w-8 text-[10px]",
  md: "h-12 w-12 text-[13px]",
  lg: "h-20 w-20 text-[22px]",
} as const;

export function playerInitials(name: string): string {
  return name
    .split(/[\s_-]+/)
    .filter(Boolean)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

export function PlayerAvatar({
  name,
  avatarUrl,
  size = "sm",
  className,
}: {
  name: string;
  avatarUrl?: string | null;
  size?: keyof typeof SIZE_CLASSES;
  className?: string;
}) {
  return (
    <span
      className={clsx(
        "inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full border border-[var(--border-strong)] bg-[var(--surface-alt)] font-semibold text-[var(--fg-muted)]",
        SIZE_CLASSES[size],
        className,
      )}
    >
      {avatarUrl ? (
        <img
          src={avatarUrl}
          alt={name}
          className="h-full w-full object-cover"
        />
      ) : (
        playerInitials(name)
      )}
    </span>
  );
}
