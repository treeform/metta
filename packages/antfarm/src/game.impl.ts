import { Container } from "@cloudflare/containers";
import type { Game as GameApi } from "./game.api.ts";
import { wrapWithLogger } from "./log-wrapper.ts";

type Ctx = ConstructorParameters<typeof Container>[0];

export class GameImpl extends Container<GameApi.Env> {
  defaultPort = 2000;

  constructor(ctx: Ctx, env: GameApi.Env) {
    super(ctx, env);
    ctx.blockConcurrencyWhile(async () => {
      const config = await ctx.storage.get<unknown>("config");
      if (config !== undefined) this.setEntrypoint(config);
    });
  }

  override async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname.endsWith("/start-game") && request.method === "POST") {
      return this.handleStart(request, url);
    }
    const segments = url.pathname.split("/").filter(Boolean);
    url.pathname = `/${segments[segments.length - 1]}`;
    return super.fetch(new Request(url, request));
  }

  private async handleStart(request: Request, url: URL): Promise<Response> {
    return this.ctx.blockConcurrencyWhile(async () => {
      if ((await this.ctx.storage.get("config")) !== undefined) {
        return Response.json({ error: "already started" }, { status: 409 });
      }
      const config = await request.json();
      await this.ctx.storage.put("config", config);
      this.setEntrypoint(config);
      await this.start();
      this.renewActivityTimeout();
      const gameUrl = `${url.origin}${url.pathname.replace(/\/start-game$/, "")}`;
      return Response.json({ gameUrl });
    });
  }

  private setEntrypoint(config: unknown): void {
    const ctxId = this.ctx.id.toString();
    const binCmd = `among_them --address:0.0.0.0 --port:2000 --config:'${JSON.stringify(config)}'`;
    this.entrypoint = ["bash", "-c", wrapWithLogger(binCmd, this.env.LOG_URL, `game-${ctxId}`)];
  }
}

export default {
  async fetch(request, env): Promise<Response> {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);
    const gameId = segments[segments.length - 2];
    if (!gameId) return new Response("missing game id", { status: 404 });
    return env.Game.get(env.Game.idFromName(gameId)).fetch(request);
  },
} satisfies ExportedHandler<GameApi.Env>;
