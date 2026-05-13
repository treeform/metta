import Link from "next/link";

import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";
import { getApiHeadersFromSession } from "@/observatory/auth/server";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

import { CreateSessionForm } from "./CreateSessionForm";

type CoworldRow = {
  id: string;
  name: string;
  version: string;
  manifest: {
    variants?: { id: string; name: string }[];
  };
};

type HostedSession = {
  session_id: string;
  game_name: string;
  player_count: number;
  slots_filled: number;
  status: string;
  lobby_url: string;
  global_url: string | null;
  created_at: string;
};

async function apiGet<T>(path: string): Promise<T> {
  const base = getObservatoryApiBaseUrl().replace(/\/+$/, "");
  const headers = await getApiHeadersFromSession();
  const response = await fetch(`${base}${path}`, {
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(
      `Observatory API ${response.status}: ${await response.text()}`,
    );
  }
  return response.json();
}

export default async function CoworldPlayPage() {
  const [coworlds, sessions] = await Promise.all([
    apiGet<CoworldRow[]>("/v2/coworlds?limit=500"),
    apiGet<HostedSession[]>("/v2/coworlds/play/sessions"),
  ]);

  return (
    <StandardPageLayout>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-foreground font-serif text-xl font-semibold">
            Coworld Play
          </h1>
          <div className="text-foreground-muted text-sm">
            Host a Coworld session and share a lobby link.
          </div>
        </div>
      </div>

      <CreateSessionForm coworlds={coworlds} />

      <section className="grid gap-3">
        <h2 className="text-foreground text-base font-semibold">
          Hosted Coworlds
        </h2>
        <div className="border-border overflow-hidden rounded border">
          <table className="w-full border-collapse text-sm">
            <thead className="bg-surface-alt text-foreground-muted">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Coworld</th>
                <th className="px-3 py-2 text-left font-medium">Players</th>
                <th className="px-3 py-2 text-left font-medium">Status</th>
                <th className="px-3 py-2 text-left font-medium">Created</th>
                <th className="px-3 py-2 text-left font-medium">Links</th>
              </tr>
            </thead>
            <tbody>
              {sessions.length === 0 ? (
                <tr>
                  <td className="text-foreground-muted px-3 py-4" colSpan={5}>
                    No hosted sessions yet.
                  </td>
                </tr>
              ) : (
                sessions.map((session) => (
                  <tr
                    key={session.session_id}
                    className="border-border border-t"
                  >
                    <td className="px-3 py-2">{session.game_name}</td>
                    <td className="px-3 py-2">
                      {session.slots_filled}/{session.player_count}
                    </td>
                    <td className="px-3 py-2">{session.status}</td>
                    <td className="px-3 py-2">
                      {new Date(session.created_at).toLocaleString()}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-2">
                        <Link
                          href={session.lobby_url}
                          className="text-accent-strong hover:underline"
                        >
                          Lobby
                        </Link>
                        {session.global_url ? (
                          <a
                            href={session.global_url}
                            className="text-accent-strong hover:underline"
                          >
                            Spectate
                          </a>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </StandardPageLayout>
  );
}
