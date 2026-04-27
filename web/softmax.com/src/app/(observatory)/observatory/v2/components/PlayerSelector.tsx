"use client";

import clsx from "clsx";
import { useEffect, useRef, useState } from "react";

import type { PlayerResponse } from "@observatory/lib/api";

import { apiPost } from "../shared";
import { Btn, Chip } from "./primitives";

export function PlayerSelector({
  players,
  selectedPlayer,
  onSelectPlayer,
  onPlayerCreated,
  onDefaultChanged,
}: {
  players: PlayerResponse[];
  selectedPlayer: PlayerResponse | null;
  onSelectPlayer: (id: string) => void;
  onPlayerCreated: (p: PlayerResponse) => void;
  onDefaultChanged: (p: PlayerResponse) => void;
}) {
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [saving, setSaving] = useState(false);
  const [defaultingPlayerId, setDefaultingPlayerId] = useState<string | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);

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

  const handleCreate = async () => {
    const trimmed = newName.trim();
    if (!trimmed) return;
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
        <span className="font-semibold">
          {selectedPlayer ? selectedPlayer.name : "Select player"}
        </span>
        <span className="text-[var(--fg-subtle)]">▾</span>
      </button>
      {open ? (
        <div className="absolute top-[calc(100%+6px)] right-0 z-30 w-[360px] max-w-[calc(100vw-24px)] overflow-hidden rounded-[4px] border border-[var(--border)] bg-[var(--surface)] shadow-lg">
          <div className="border-b border-[var(--border)] px-3 py-2">
            <div className="eyebrow text-[9px] text-[var(--fg-muted)]">
              My players
            </div>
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
                  <button
                    type="button"
                    onClick={() => {
                      onSelectPlayer(p.id);
                    }}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="flex items-center gap-2">
                      <span className="truncate text-[13px] font-semibold text-[var(--ink)]">
                        {p.name}
                      </span>
                      {p.is_default ? <Chip tone="info">Default</Chip> : null}
                    </div>
                  </button>
                  {!p.is_default ? (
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
                {error ? (
                  <span className="text-[11px] text-[var(--err)]">{error}</span>
                ) : null}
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
        </div>
      ) : null}
    </div>
  );
}
