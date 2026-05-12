"use client";

import { useEffect, useRef, useState } from "react";

import type { PlayerResponse } from "@observatory/lib/api";

import { apiDelete, apiPostForm } from "../shared";
import { PlayerAvatar } from "./PlayerAvatar";

type AvatarResponse = {
  avatar_url: string | null;
};

export function PlayerAvatarEditor({
  player,
  onChanged,
}: {
  player: PlayerResponse;
  onChanged: () => void;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [avatarUrl, setAvatarUrl] = useState(player.avatar_url ?? null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setAvatarUrl(player.avatar_url ?? null);
  }, [player.avatar_url]);

  async function uploadAvatar(file: File | null) {
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    setSaving(true);
    setError(null);
    try {
      const response = await apiPostForm<AvatarResponse>(
        `/v2/players/${encodeURIComponent(player.id)}/avatar`,
        formData,
      );
      setAvatarUrl(response.avatar_url);
      onChanged();
    } catch (uploadError: unknown) {
      setError(
        uploadError instanceof Error
          ? uploadError.message
          : String(uploadError),
      );
    } finally {
      setSaving(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function deleteAvatar() {
    setSaving(true);
    setError(null);
    try {
      const response = await apiDelete<AvatarResponse>(
        `/v2/players/${encodeURIComponent(player.id)}/avatar`,
      );
      setAvatarUrl(response.avatar_url);
      onChanged();
    } catch (deleteError: unknown) {
      setError(
        deleteError instanceof Error
          ? deleteError.message
          : String(deleteError),
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex items-start gap-3">
      <PlayerAvatar name={player.name} imageUrl={avatarUrl} size={48} alt="" />
      <div className="space-y-1">
        <input
          ref={inputRef}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/gif"
          className="sr-only"
          onChange={(event) =>
            void uploadAvatar(event.target.files?.[0] ?? null)
          }
        />
        <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] font-semibold">
          <button
            type="button"
            disabled={saving}
            onClick={() => inputRef.current?.click()}
            className="text-[var(--accent-strong)] hover:underline disabled:opacity-50"
          >
            {saving ? "Saving..." : avatarUrl ? "Change avatar" : "Add avatar"}
          </button>
          {avatarUrl ? (
            <button
              type="button"
              disabled={saving}
              onClick={() => void deleteAvatar()}
              className="text-[var(--fg-muted)] hover:text-[var(--err)] hover:underline disabled:opacity-50"
            >
              Remove
            </button>
          ) : null}
        </div>
        {error ? (
          <div className="max-w-[180px] text-[11px] text-[var(--err)]">
            {error}
          </div>
        ) : null}
      </div>
    </div>
  );
}
