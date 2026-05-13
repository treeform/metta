import Link from "next/link";
import { notFound } from "next/navigation";

import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

type PlayerSlot = {
  slot: number;
  label: string;
  joined_at: string | null;
};

type PlaySessionState = {
  game_name: string;
  player_count: number;
  slots_filled: number;
  allow_spectators: boolean;
  global_url: string | null;
  status: string;
  players: PlayerSlot[];
};

type LobbyPageProps = {
  params: Promise<{ sessionId: string }>;
};

async function loadSession(sessionId: string): Promise<PlaySessionState> {
  const base = getObservatoryApiBaseUrl().replace(/\/+$/, "");
  const response = await fetch(
    `${base}/v2/coworlds/play/session/${sessionId}`,
    {
      cache: "no-store",
    },
  );
  if (response.status === 404) {
    notFound();
  }
  if (!response.ok) {
    throw new Error(
      `Observatory API ${response.status}: ${await response.text()}`,
    );
  }
  return response.json();
}

export default async function CoworldPlayLobbyPage({ params }: LobbyPageProps) {
  const { sessionId } = await params;
  const session = await loadSession(sessionId);

  return (
    <StandardPageLayout>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-foreground font-serif text-xl font-semibold">
            {session.game_name}
          </h1>
          <div className="text-foreground-muted font-mono text-xs">
            {sessionId}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`/observatory/v2/coworld-play/${sessionId}/join`}
            className="bg-accent text-accent-foreground hover:bg-accent-strong rounded px-3 py-2 text-sm font-medium no-underline transition-colors"
          >
            Join Session
          </Link>
          {session.global_url ? (
            <a
              href={session.global_url}
              className="border-border bg-surface hover:bg-surface-alt rounded border px-3 py-2 text-sm no-underline transition-colors"
            >
              Spectate
            </a>
          ) : null}
        </div>
      </div>

      <div className="border-border bg-surface rounded border">
        <div className="border-border border-b px-4 py-3 text-sm">
          <span className="text-foreground-muted">Status</span>{" "}
          <span className="font-medium">{session.status}</span>
          <span className="text-foreground-muted"> · </span>
          <span className="font-medium">
            {session.slots_filled}/{session.player_count}
          </span>{" "}
          <span className="text-foreground-muted">players</span>
        </div>
        <div className="grid gap-2 p-4 sm:grid-cols-2 lg:grid-cols-3">
          {session.players.map((player) => (
            <div
              key={player.slot}
              className="border-border bg-background rounded border p-3"
            >
              <div className="text-sm font-medium">{player.label}</div>
              <div className="text-foreground-muted text-xs">
                {player.joined_at ? "Joined" : "Open"}
              </div>
            </div>
          ))}
        </div>
      </div>
    </StandardPageLayout>
  );
}
