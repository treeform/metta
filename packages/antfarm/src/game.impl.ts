import { Container } from "@cloudflare/containers";
import type { Game as GameApi } from "./game.api.ts";
import { wrapWithLogger } from "./log-wrapper.ts";

type Ctx = ConstructorParameters<typeof Container>[0];

function shellQuote(s: string): string {
  return `'${s.replace(/'/g, "'\\''")}'`;
}

// CoGame container contract: game listens on :8080 and exposes /healthz,
// /clients/{player,global,admin,replay}, and websocket /player, /global,
// /admin, /replay. The runner provides COGAME_CONFIG_URI, COGAME_RESULTS_URI,
// COGAME_SAVE_REPLAY_URI for the game to GET its config and POST its outputs.
export class GameImpl extends Container<GameApi.Env> {
  defaultPort = 8080;

  constructor(ctx: Ctx, env: GameApi.Env) {
    super(ctx, env);
    ctx.blockConcurrencyWhile(async () => {
      const gameBaseUrl = await ctx.storage.get<string>("gameBaseUrl");
      if (gameBaseUrl) await this.setupContainer(gameBaseUrl);
    });
  }

  override async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);
    const innerPath = "/" + segments.slice(1).join("/");

    if (innerPath === "/start-game" && request.method === "POST") {
      return this.handleStart(request, url);
    }
    if (innerPath === "/config" && request.method === "GET") {
      return this.handleGetConfig();
    }
    if (innerPath === "/results" && request.method === "POST") {
      return this.handleStoreOutput(request, "results");
    }
    if (innerPath === "/replay" && request.method === "POST") {
      return this.handleStoreOutput(request, "replay");
    }
    if (innerPath === "/results" && request.method === "GET") {
      return this.handleGetOutput("results");
    }
    if (innerPath === "/replay" && request.method === "GET") {
      return this.handleGetOutput("replay");
    }

    url.pathname = innerPath;
    return super.fetch(new Request(url, request));
  }

  private async handleStart(request: Request, url: URL): Promise<Response> {
    const config = await request.json();
    const gameBaseUrl = `${url.origin}${url.pathname.replace(/\/start-game$/, "")}`;
    const isFirst = await this.ctx.blockConcurrencyWhile(async () => {
      if ((await this.ctx.storage.get("config")) !== undefined) return false;
      await this.ctx.storage.put("config", config);
      await this.ctx.storage.put("gameBaseUrl", gameBaseUrl);
      await this.setupContainer(gameBaseUrl);
      return true;
    });
    if (!isFirst) return Response.json({ error: "already started" }, { status: 409 });
    // Start the container OUTSIDE blockConcurrencyWhile because the python
    // container will loop back to GET /config on this same DO during boot;
    // holding the lock during start() would deadlock that loopback.
    await this.start();
    // Container.start() returns when the TCP port is bound, but FastAPI
    // startup is async and players will get connection errors if they hit
    // /player before the application is ready. Block until /healthz is OK
    // so the episode worker can fan out to players safely.
    await this.waitForHealthz();
    this.renewActivityTimeout();
    return Response.json({ gameUrl: gameBaseUrl });
  }

  private async waitForHealthz(): Promise<void> {
    const deadline = Date.now() + 30_000;
    while (Date.now() < deadline) {
      try {
        const res = await super.fetch(new Request("http://container/healthz"));
        if (res.ok) return;
      } catch {
        // container not yet listening; retry
      }
      await new Promise((r) => setTimeout(r, 200));
    }
    throw new Error("Game container did not become healthy within 30s");
  }

  private async handleGetConfig(): Promise<Response> {
    const config = await this.ctx.storage.get<unknown>("config");
    if (config === undefined) return new Response("not started", { status: 404 });
    return Response.json(config);
  }

  private async handleStoreOutput(request: Request, key: "results" | "replay"): Promise<Response> {
    const body = await request.json();
    await this.ctx.storage.put(key, body);
    return new Response("ok");
  }

  private async handleGetOutput(key: "results" | "replay"): Promise<Response> {
    const body = await this.ctx.storage.get<unknown>(key);
    if (body === undefined) return new Response("not yet", { status: 404 });
    return Response.json(body);
  }

  private async setupContainer(gameBaseUrl: string): Promise<void> {
    const config = await this.ctx.storage.get<unknown>("config");
    // CoGame contract: the runner provides COGAME_CONFIG_URI for the game to
    // GET its config. We use a file:// URI and inline the config JSON via an
    // env var because Cloudflare's WAF blocks the Python-urllib User-Agent
    // (error 1010), so an HTTP loopback to the worker fails. The spec
    // explicitly requires games to support file:// URIs for this reason.
    // Results/replay are also file:// for now; retrieving them after the game
    // ends is a follow-up (needs a sidecar or a paintarena-side endpoint).
    this.envVars = {
      COGAME_CONFIG_URI: "file:///cogame/config.json",
      COGAME_RESULTS_URI: "file:///cogame/results.json",
      COGAME_SAVE_REPLAY_URI: "file:///cogame/replay.json",
      COGAME_CONFIG_JSON: JSON.stringify(config),
      COGAME_BASE_URL: gameBaseUrl,
    };
    const argv = JSON.parse(this.env.RUN) as string[];
    const cmd = argv.map(shellQuote).join(" ");
    const ctxId = this.ctx.id.toString();
    const prelude = `mkdir -p /cogame && printf %s "$COGAME_CONFIG_JSON" > /cogame/config.json`;
    this.entrypoint = ["bash", "-c", wrapWithLogger(cmd, this.env.LOG_URL, `game-${ctxId}`, prelude)];
  }
}

export default {
  async fetch(request, env): Promise<Response> {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);
    const gameId = segments[0];
    if (!gameId) return new Response("missing game id", { status: 404 });
    return env.Game.get(env.Game.idFromName(gameId)).fetch(request);
  },
} satisfies ExportedHandler<GameApi.Env>;
