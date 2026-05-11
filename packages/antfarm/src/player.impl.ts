import { Container } from "@cloudflare/containers";
import type { Player as PlayerApi } from "./player.api.ts";
import { wrapWithLogger } from "./log-wrapper.ts";

type Ctx = ConstructorParameters<typeof Container>[0];

interface PlayerState {
  gameUrl: string;
  name: string;
}

export class PlayerImpl extends Container<PlayerApi.Env> {
  constructor(ctx: Ctx, env: PlayerApi.Env) {
    super(ctx, env);
    ctx.blockConcurrencyWhile(async () => {
      const state = await ctx.storage.get<PlayerState>("state");
      if (state) this.setEntrypoint(state);
    });
  }

  override async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname.endsWith("/start-player") && request.method === "POST") {
      return this.handleStart(request);
    }
    const segments = url.pathname.split("/").filter(Boolean);
    url.pathname = `/${segments[segments.length - 1]}`;
    return super.fetch(new Request(url, request));
  }

  private async handleStart(request: Request): Promise<Response> {
    return this.ctx.blockConcurrencyWhile(async () => {
      if ((await this.ctx.storage.get("state")) !== undefined) {
        return Response.json({ error: "already started" }, { status: 409 });
      }
      const state = (await request.json()) as PlayerState;
      await this.ctx.storage.put("state", state);
      this.setEntrypoint(state);
      await this.start();
      this.renewActivityTimeout();
      return Response.json({});
    });
  }

  private setEntrypoint(state: PlayerState): void {
    const ctxId = this.ctx.id.toString();
    const binCmd = `${this.env.BIN} --url:${state.gameUrl} --name:${state.name}`;
    this.entrypoint = ["bash", "-c", wrapWithLogger(binCmd, this.env.LOG_URL, `player-${ctxId}`)];
    if (this.env.OPENAI_KEY !== undefined) {
      this.envVars = { OPENAI_KEY: this.env.OPENAI_KEY };
    }
  }
}

export default {
  async fetch(request, env): Promise<Response> {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);
    const playerId = segments[segments.length - 2];
    if (!playerId) return new Response("missing player id", { status: 404 });
    return env.Player.get(env.Player.idFromName(playerId)).fetch(request);
  },
} satisfies ExportedHandler<PlayerApi.Env>;
