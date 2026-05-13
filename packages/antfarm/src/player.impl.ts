import { Container } from "@cloudflare/containers";
import type { Player as PlayerApi } from "./player.api.ts";
import { wrapWithLogger } from "./log-wrapper.ts";

type Ctx = ConstructorParameters<typeof Container>[0];

function shellQuote(s: string): string {
  return `'${s.replace(/'/g, "'\\''")}'`;
}

interface PlayerState {
  engineWsUrl: string;
}

// CoGame container contract: the player container reads COGAMES_ENGINE_WS_URL
// and connects to the game's /player websocket. No HTTP surface needed.
export class PlayerImpl extends Container<PlayerApi.Env> {
  constructor(ctx: Ctx, env: PlayerApi.Env) {
    super(ctx, env);
    ctx.blockConcurrencyWhile(async () => {
      const state = await ctx.storage.get<PlayerState>("state");
      if (state) this.setupContainer(state.engineWsUrl);
    });
  }

  override async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);
    const innerPath = "/" + segments.slice(1).join("/");
    if (innerPath === "/start-player" && request.method === "POST") {
      return this.handleStart(request);
    }
    return new Response("Not found", { status: 404 });
  }

  private async handleStart(request: Request): Promise<Response> {
    const state = (await request.json()) as PlayerState;
    const isFirst = await this.ctx.blockConcurrencyWhile(async () => {
      if ((await this.ctx.storage.get("state")) !== undefined) return false;
      await this.ctx.storage.put("state", state);
      this.setupContainer(state.engineWsUrl);
      return true;
    });
    if (!isFirst) return Response.json({ error: "already started" }, { status: 409 });
    await this.start();
    this.renewActivityTimeout();
    return Response.json({});
  }

  private setupContainer(engineWsUrl: string): void {
    this.envVars = { COGAMES_ENGINE_WS_URL: engineWsUrl };
    const argv = JSON.parse(this.env.RUN) as string[];
    const cmd = argv.map(shellQuote).join(" ");
    const ctxId = this.ctx.id.toString();
    this.entrypoint = ["bash", "-c", wrapWithLogger(cmd, this.env.LOG_URL, `player-${ctxId}`)];
  }
}

export default {
  async fetch(request, env): Promise<Response> {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);
    const playerId = segments[0];
    if (!playerId) return new Response("missing player id", { status: 404 });
    return env.Player.get(env.Player.idFromName(playerId)).fetch(request);
  },
} satisfies ExportedHandler<PlayerApi.Env>;
