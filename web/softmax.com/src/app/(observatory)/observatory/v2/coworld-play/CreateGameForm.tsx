"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";

type CoworldVariant = {
  id: string;
  name: string;
};

type CoworldOption = {
  id: string;
  name: string;
  version: string;
  manifest: {
    variants?: CoworldVariant[];
  };
};

export function CreateGameForm({ coworlds }: { coworlds: CoworldOption[] }) {
  const router = useRouter();
  const [coworldId, setCoworldId] = useState(coworlds[0]?.id ?? "");
  const [variantId, setVariantId] = useState("");
  const [playerCount, setPlayerCount] = useState("2");
  const [allowSpectators, setAllowSpectators] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedCoworld = useMemo(
    () => coworlds.find((coworld) => coworld.id === coworldId),
    [coworldId, coworlds],
  );
  const variants = selectedCoworld?.manifest.variants ?? [];

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);

    const response = await fetch("/api/observatory/v2/coworlds/play/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        coworld_id: coworldId,
        variant_id: variantId || null,
        player_count: Number(playerCount),
        allow_spectators: allowSpectators,
      }),
    });

    if (!response.ok) {
      setSubmitting(false);
      setError(await response.text());
      return;
    }

    const session = (await response.json()) as { lobby_url: string };
    router.push(session.lobby_url);
  }

  if (coworlds.length === 0) {
    return (
      <div className="border-border bg-surface-alt text-foreground-muted rounded border p-4 text-sm">
        Upload a Coworld before creating a hosted game.
      </div>
    );
  }

  return (
    <form
      onSubmit={submit}
      className="border-border bg-surface rounded border p-4"
    >
      <div className="grid gap-3 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_120px_auto] md:items-end">
        <label className="grid gap-1 text-sm">
          <span className="text-foreground-muted">Coworld</span>
          <select
            value={coworldId}
            onChange={(event) => {
              setCoworldId(event.target.value);
              setVariantId("");
            }}
            className="border-border bg-background h-9 rounded border px-2"
          >
            {coworlds.map((coworld) => (
              <option key={coworld.id} value={coworld.id}>
                {coworld.name}:{coworld.version}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          <span className="text-foreground-muted">Variant</span>
          <select
            value={variantId}
            onChange={(event) => setVariantId(event.target.value)}
            className="border-border bg-background h-9 rounded border px-2"
          >
            <option value="">Default</option>
            {variants.map((variant) => (
              <option key={variant.id} value={variant.id}>
                {variant.name}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          <span className="text-foreground-muted">Players</span>
          <input
            value={playerCount}
            onChange={(event) => setPlayerCount(event.target.value)}
            min={1}
            type="number"
            className="border-border bg-background h-9 rounded border px-2"
          />
        </label>
        <label className="flex h-9 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={allowSpectators}
            onChange={(event) => setAllowSpectators(event.target.checked)}
          />
          <span>Spectators</span>
        </label>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <button
          type="submit"
          disabled={submitting || !coworldId}
          className="bg-accent text-accent-foreground hover:bg-accent-strong disabled:bg-foreground-muted h-9 rounded px-3 text-sm font-medium transition-colors"
        >
          {submitting ? "Creating..." : "Create Game"}
        </button>
        {error ? (
          <span className="text-danger text-sm" role="alert">
            {error}
          </span>
        ) : null}
      </div>
    </form>
  );
}
