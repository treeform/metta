"use client";

import clsx from "clsx";
import { useEffect, useRef, useState } from "react";

import type { PlayerResponse } from "@observatory/lib/api";

import { apiDelete, apiPatch, apiPost, apiPostForm } from "../shared";
import { PlayerAvatar } from "./PlayerAvatar";
import { Btn, Chip } from "./primitives";

const MAX_ACTIVE_PLAYERS = 2;

export function PlayerSelector({
  players,
  selectedPlayer,
  onSelectPlayer,
  onOpenPlayer,
  onPlayerCreated,
  onDefaultChanged,
  onPlayerUpdated,
}: {
  players: PlayerResponse[];
  selectedPlayer: PlayerResponse | null;
  onSelectPlayer: (id: string) => void;
  onOpenPlayer?: (id: string) => void;
  onPlayerCreated: (p: PlayerResponse) => void;
  onDefaultChanged: (p: PlayerResponse) => void;
  onPlayerUpdated?: (p: PlayerResponse) => void;
}) {
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [saving, setSaving] = useState(false);
  const [defaultingPlayerId, setDefaultingPlayerId] = useState<string | null>(
    null,
  );
  const [editingPlayerId, setEditingPlayerId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [avatarPlayerId, setAvatarPlayerId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const canCreatePlayer = players.length < MAX_ACTIVE_PLAYERS;

  useEffect(() => {
    if (!open) return;
    const onDocClick = (event: MouseEvent) => {
      if (!rootRef.current) return;
      if (!rootRef.current.contains(event.target as Node)) {
        setOpen(false);
        setAdding(false);
        setError(null);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  useEffect(() => {
    if (canCreatePlayer) return;
    setAdding(false);
    setNewName("");
    setError(null);
  }, [canCreatePlayer]);

  const handleCreate = async () => {
    const trimmed = newName.trim();
    if (!trimmed || !canCreatePlayer) return;
    setSaving(true);
    setError(null);
    try {
      const created = await apiPost<PlayerResponse>("/players", {
        name: trimmed,
      });
      onPlayerCreated(created);
      setNewName("");
      setAdding(false);
      setOpen(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const handleSetDefault = async (player: PlayerResponse) => {
    setDefaultingPlayerId(player.id);
    setError(null);
    try {
      const updated = await apiPost<PlayerResponse>(
        `/players/${encodeURIComponent(player.id)}/default`,
        {},
      );
      onDefaultChanged(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDefaultingPlayerId(null);
    }
  };

  const handleRename = async (player: PlayerResponse) => {
    const trimmed = editName.trim();
    if (!trimmed || trimmed === player.name) {
      setEditingPlayerId(null);
      setEditName("");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const updated = await apiPatch<PlayerResponse>(
        `/players/${encodeURIComponent(player.id)}`,
        { name: trimmed },
      );
      onPlayerUpdated?.(updated);
      setEditingPlayerId(null);
      setEditName("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const handleAvatarUpload = async (player: PlayerResponse, file: File) => {
    setAvatarPlayerId(player.id);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const result = await apiPostForm<{ avatar_url: string | null }>(
        `/v2/players/${encodeURIComponent(player.id)}/avatar`,
        form,
      );
      onPlayerUpdated?.({ ...player, avatar_url: result.avatar_url });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setAvatarPlayerId(null);
    }
  };

  const handleAvatarRemove = async (player: PlayerResponse) => {
    setAvatarPlayerId(player.id);
    setError(null);
    try {
      await apiDelete<void>(
        `/v2/players/${encodeURIComponent(player.id)}/avatar`,
      );
      onPlayerUpdated?.({ ...player, avatar_url: null });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setAvatarPlayerId(null);
    }
  };

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        aria-label={`Player: ${selectedPlayer ? selectedPlayer.name : "Select player"}`}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-7 items-center gap-1.5 rounded-[4px] border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-[12px] leading-none text-[var(--ink)] hover:bg-[var(--surface-alt)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
      >
        <span className="eyebrow text-[9px] text-[var(--fg-muted)]">
          Player
        </span>
        {selectedPlayer ? (
          <PlayerAvatar
            name={selectedPlayer.name}
            avatarUrl={selectedPlayer.avatar_url}
            size="sm"
            className="h-5 w-5 text-[8px]"
          />
        ) : null}
        <span className="font-semibold">
          {selectedPlayer ? selectedPlayer.name : "Select player"}
        </span>
        <span className="text-[var(--fg-subtle)]">▾</span>
      </button>
      {open ? (
        <div className="absolute top-[calc(100%+6px)] right-0 z-30 w-[360px] max-w-[calc(100vw-24px)] overflow-hidden rounded-[4px] border border-[var(--border)] bg-[var(--surface)] shadow-lg">
          <div className="flex items-center justify-between gap-3 border-b border-[var(--border)] px-3 py-2">
            <div className="eyebrow text-[9px] text-[var(--fg-muted)]">
              My players
            </div>
            {selectedPlayer && onOpenPlayer ? (
              <button
                type="button"
                onClick={() => {
                  onOpenPlayer(selectedPlayer.id);
                  setOpen(false);
                  setAdding(false);
                  setError(null);
                }}
                className="rounded-[3px] px-2 py-1 text-[11px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)]"
              >
                View profile
              </button>
            ) : null}
          </div>
          <div className="max-h-[260px] overflow-y-auto">
            {players.map((p) => {
              const selected = selectedPlayer?.id === p.id;
              return (
                <div
                  key={p.id}
                  className={clsx(
                    "flex items-center gap-2 border-b border-[var(--border)] px-3 py-2 last:border-b-0",
                    selected && "bg-[var(--accent-soft)]",
                  )}
                >
                  <label
                    className={clsx(
                      "group relative shrink-0 rounded-full transition-colors focus-within:ring-2 focus-within:ring-[var(--accent-strong)]",
                      avatarPlayerId === p.id
                        ? "cursor-wait opacity-60"
                        : "cursor-pointer hover:bg-[var(--accent-soft)]",
                    )}
                    title="Update photo"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <PlayerAvatar
                      name={p.name}
                      avatarUrl={p.avatar_url}
                      className="transition-colors group-hover:border-[var(--accent-strong)] group-hover:bg-[var(--accent-soft)] group-hover:text-[var(--accent-strong)]"
                    />
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,image/gif"
                      className="hidden"
                      disabled={avatarPlayerId != null}
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) void handleAvatarUpload(p, file);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  <div className="min-w-0 flex-1">
                    {editingPlayerId === p.id ? (
                      <input
                        autoFocus
                        value={editName}
                        disabled={saving}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => setEditName(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") void handleRename(p);
                          if (e.key === "Escape") {
                            setEditingPlayerId(null);
                            setEditName("");
                            setError(null);
                          }
                        }}
                        className="w-full rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-[13px] focus:border-[var(--accent-strong)] focus:outline-none"
                      />
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          onSelectPlayer(p.id);
                        }}
                        className="flex min-w-0 items-center gap-2 text-left"
                      >
                        <span className="truncate text-[13px] font-semibold text-[var(--ink)]">
                          {p.name}
                        </span>
                        {p.is_default ? <Chip tone="info">Default</Chip> : null}
                      </button>
                    )}
                  </div>
                  {editingPlayerId === p.id ? (
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => void handleRename(p)}
                        disabled={saving || !editName.trim()}
                        className="rounded-[3px] border border-[var(--border)] px-2 py-1 text-[11px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {saving ? "Saving..." : "Save"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingPlayerId(null);
                          setEditName("");
                          setError(null);
                        }}
                        disabled={saving}
                        className="rounded-[3px] px-2 py-1 text-[11px] font-semibold text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setEditingPlayerId(p.id);
                        setEditName(p.name);
                        setError(null);
                      }}
                      className="shrink-0 rounded-[3px] px-2 py-1 text-[11px] font-semibold text-[var(--fg-muted)] hover:bg-[var(--surface-alt)]"
                    >
                      Rename
                    </button>
                  )}
                  {p.avatar_url && editingPlayerId !== p.id ? (
                    <button
                      type="button"
                      onClick={() => void handleAvatarRemove(p)}
                      disabled={avatarPlayerId != null}
                      className="shrink-0 rounded-[3px] px-2 py-1 text-[11px] font-semibold text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      Remove photo
                    </button>
                  ) : null}
                  {!p.is_default && editingPlayerId !== p.id ? (
                    <button
                      type="button"
                      onClick={() => void handleSetDefault(p)}
                      disabled={defaultingPlayerId != null}
                      className="shrink-0 rounded-[3px] border border-[var(--border)] px-2 py-1 text-[11px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {defaultingPlayerId === p.id
                        ? "Saving..."
                        : "Make default"}
                    </button>
                  ) : null}
                </div>
              );
            })}
          </div>
          {error ? (
            <div className="border-t border-[var(--border)] px-3 py-2 text-[11px] text-[var(--err)]">
              {error}
            </div>
          ) : null}
          {canCreatePlayer ? (
            <div className="border-t border-[var(--border)]">
              {adding ? (
                <div className="flex flex-col gap-2 p-3">
                  <input
                    autoFocus
                    value={newName}
                    disabled={saving}
                    placeholder="Player name"
                    onChange={(e) => setNewName(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void handleCreate();
                      if (e.key === "Escape") {
                        setAdding(false);
                        setNewName("");
                        setError(null);
                      }
                    }}
                    className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-[13px] focus:border-[var(--accent-strong)] focus:outline-none"
                  />
                  <div className="flex justify-end gap-2">
                    <Btn
                      tone="ghost"
                      size="sm"
                      onClick={() => {
                        setAdding(false);
                        setNewName("");
                        setError(null);
                      }}
                      disabled={saving}
                    >
                      Cancel
                    </Btn>
                    <Btn
                      tone="primary"
                      size="sm"
                      onClick={() => void handleCreate()}
                      disabled={saving || !newName.trim()}
                    >
                      {saving ? "Saving..." : "Add"}
                    </Btn>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setAdding(true)}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)]"
                >
                  + Add Player
                </button>
              )}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
