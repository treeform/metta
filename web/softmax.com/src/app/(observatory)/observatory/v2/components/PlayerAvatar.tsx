"use client";

import clsx from "clsx";
import type { CSSProperties } from "react";

const DEFAULT_AVATARS = [
  "/cogames/roles/scout.png",
  "/cogames/roles/miner.png",
  "/cogames/roles/aligner.png",
  "/cogames/roles/scrambler.png",
  "/cogames/roles/cog.png",
];

const AVATAR_BG_COLORS = ["#7a9a6b", "#c9a84c", "#5b7fa6", "#9a7b6b"];
const SIZE_CLASSES = {
  sm: "h-8 w-8 text-[10px]",
  md: "h-12 w-12 text-[13px]",
  lg: "h-20 w-20 text-[22px]",
} as const;

function hashName(name: string): number {
  let hash = 0;
  for (let i = 0; i < name.length; i++) {
    hash = (hash * 31 + name.charCodeAt(i)) | 0;
  }
  return Math.abs(hash);
}

export function avatarImageForName(name: string): string {
  const hash = hashName(name);
  return DEFAULT_AVATARS[hash % DEFAULT_AVATARS.length];
}

export function avatarBackgroundForName(name: string): string {
  const hash = hashName(name);
  return AVATAR_BG_COLORS[hash % AVATAR_BG_COLORS.length];
}

export function PlayerAvatar({
  name,
  size = 40,
  imageUrl,
  avatarUrl,
  alt = name,
  className,
  style,
}: {
  name: string;
  size?: number | keyof typeof SIZE_CLASSES;
  imageUrl?: string | null;
  avatarUrl?: string | null;
  alt?: string;
  className?: string;
  style?: CSSProperties;
}) {
  const numericSize = typeof size === "number";
  return (
    <div
      className={clsx(
        "shrink-0 overflow-hidden rounded-full",
        !numericSize && SIZE_CLASSES[size],
        className,
      )}
      style={{
        width: numericSize ? size : undefined,
        height: numericSize ? size : undefined,
        background: avatarBackgroundForName(name),
        border: "none",
        ...style,
      }}
    >
      <img
        src={imageUrl ?? avatarUrl ?? avatarImageForName(name)}
        alt={alt}
        className="h-full w-full object-cover"
      />
    </div>
  );
}
