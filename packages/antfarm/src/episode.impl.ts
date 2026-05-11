import type { Episode } from "./episode.api.ts";

interface StartGameRequest {
  game: {
    url: string;
    config: unknown;
  };
  players: Array<{ name: string; url: string }>;
}

async function handleLog(request: Request): Promise<Response> {
  const source = request.headers.get("X-Source") ?? "unknown";
  const body = await request.text();
  for (const line of body.split("\n")) {
    if (line.length === 0) continue;
    console.log(`[${source}] ${line}`);
  }
  return new Response("ok");
}

async function handleStartGame(request: Request): Promise<Response> {
  try {
    const body = (await request.json()) as StartGameRequest;
    const gameId = crypto.randomUUID();

    const gameStartUrl = `${body.game.url.replace(/\/$/, "")}/${gameId}/start-game`;
    const gameRes = await fetch(gameStartUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body.game.config),
    });
    if (!gameRes.ok) {
      const err = await gameRes.text();
      return Response.json(
        { error: `game start failed (${gameRes.status}): ${err}` },
        { status: 502 },
      );
    }
    const { gameUrl } = (await gameRes.json()) as { gameUrl: string };
    const playerUrl = `${gameUrl}/player`;
    const gameGlobalUrl = `${gameUrl}/global`;

    const players = await Promise.all(
      body.players.map(async (p) => {
        const playerId = `${crypto.randomUUID()}-${p.name}`;
        const playerStartUrl = `${p.url.replace(/\/$/, "")}/${playerId}/start-player`;
        const playerRes = await fetch(playerStartUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ gameUrl: playerUrl, name: p.name }),
        });
        if (!playerRes.ok) {
          const err = await playerRes.text();
          throw new Error(`player ${p.name} start failed (${playerRes.status}): ${err}`);
        }
        return { playerId, name: p.name };
      }),
    );

    return Response.json({ game: { gameId, gameUrl, gameGlobalUrl }, players });
  } catch (err) {
    console.error("startGame failed:", err);
    return Response.json({ error: String(err) }, { status: 400 });
  }
}

export default {
  async fetch(request): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/games" && request.method === "POST") {
      return handleStartGame(request);
    }
    if (url.pathname === "/log" && request.method === "POST") {
      return handleLog(request);
    }
    return new Response("Not found", { status: 404 });
  },
} satisfies ExportedHandler<Episode.Env>;
