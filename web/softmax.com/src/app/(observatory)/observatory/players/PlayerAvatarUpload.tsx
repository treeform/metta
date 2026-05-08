"use client";

import { use, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { AppContext } from "@observatory-app/AppContext";

type PlayerAvatarUploadProps = {
  playerId: string;
  playerName: string;
  currentAvatarUrl: string | null;
};

export function PlayerAvatarUpload({
  playerId,
  playerName,
  currentAvatarUrl,
}: PlayerAvatarUploadProps) {
  const { repo } = use(AppContext);
  const [avatarUrl, setAvatarUrl] = useState(currentAvatarUrl);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const router = useRouter();

  async function handleUpload(file: File) {
    setUploading(true);
    try {
      const data = await repo.uploadPlayerAvatar(playerId, file);
      setAvatarUrl(data.avatar_url);
      router.refresh();
    } finally {
      setUploading(false);
    }
  }

  async function handleRemove() {
    setUploading(true);
    try {
      await repo.deletePlayerAvatar(playerId);
      setAvatarUrl(null);
      router.refresh();
    } finally {
      setUploading(false);
    }
  }

  const initials = playerName
    .split(/[\s_-]+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        className="bg-surface-alt border-border-strong relative flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full border transition-opacity hover:opacity-80"
        onClick={() => fileRef.current?.click()}
        disabled={uploading}
      >
        {avatarUrl ? (
          <img
            src={avatarUrl}
            alt={playerName}
            className="h-full w-full object-cover"
          />
        ) : (
          <span className="text-foreground-muted text-xs font-medium">
            {initials}
          </span>
        )}
        {uploading && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/30">
            <div className="border-surface h-4 w-4 animate-spin rounded-full border-2 border-t-transparent" />
          </div>
        )}
      </button>

      <div className="flex gap-2">
        <button
          type="button"
          className="text-accent-strong hover:text-accent text-xs font-medium"
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
        >
          {avatarUrl ? "Change" : "Upload"}
        </button>
        {avatarUrl && (
          <button
            type="button"
            className="text-foreground-muted hover:text-foreground text-xs"
            onClick={handleRemove}
            disabled={uploading}
          >
            Remove
          </button>
        )}
      </div>

      <input
        ref={fileRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/gif"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void handleUpload(file);
          e.target.value = "";
        }}
      />
    </div>
  );
}
