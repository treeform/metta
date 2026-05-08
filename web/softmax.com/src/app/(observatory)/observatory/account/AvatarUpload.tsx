"use client";

import { useRef, useState } from "react";

type AvatarUploadProps = {
  currentImage: string | null;
  userName: string;
};

export function AvatarUpload({ currentImage, userName }: AvatarUploadProps) {
  const [image, setImage] = useState(currentImage);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function handleUpload(file: File) {
    setUploading(true);
    const form = new FormData();
    form.append("file", file);

    const res = await fetch("/api/user/avatar", { method: "POST", body: form });
    if (res.ok) {
      const data = (await res.json()) as { image: string };
      setImage(data.image);
    }
    setUploading(false);
  }

  async function handleRemove() {
    setUploading(true);
    const res = await fetch("/api/user/avatar", { method: "DELETE" });
    if (res.ok) {
      setImage(null);
    }
    setUploading(false);
  }

  const initials = userName
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="flex items-center gap-4">
      <button
        type="button"
        className="bg-surface-alt border-border-strong relative flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-full border-2 transition-opacity hover:opacity-80"
        onClick={() => fileRef.current?.click()}
        disabled={uploading}
      >
        {image ? (
          <img
            src={image}
            alt={userName}
            className="h-full w-full object-cover"
          />
        ) : (
          <span className="text-foreground-muted text-lg font-medium">
            {initials}
          </span>
        )}
        {uploading && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/30">
            <div className="border-surface h-5 w-5 animate-spin rounded-full border-2 border-t-transparent" />
          </div>
        )}
      </button>

      <div className="flex flex-col gap-1">
        <button
          type="button"
          className="text-accent-strong hover:text-accent text-sm font-medium"
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
        >
          {image ? "Change photo" : "Upload photo"}
        </button>
        {image && (
          <button
            type="button"
            className="text-foreground-muted hover:text-foreground text-sm"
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
