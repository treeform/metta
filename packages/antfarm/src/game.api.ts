import type { DurableObjectNamespace, Rpc } from "@cloudflare/workers-types";

export namespace Game {
  export interface Api extends Rpc.DurableObjectBranded {
    fetch(request: Request): Response | Promise<Response>;
  }

  export interface Env {
    Game: DurableObjectNamespace<Api>;
    LOG_URL: string;
  }
}
