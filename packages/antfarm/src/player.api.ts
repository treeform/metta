import type { DurableObjectNamespace, Rpc } from "@cloudflare/workers-types";

export namespace Player {
  export interface Api extends Rpc.DurableObjectBranded {
    fetch(request: Request): Response | Promise<Response>;
  }

  export interface Env {
    Player: DurableObjectNamespace<Api>;
    LOG_URL: string;
    // JSON-encoded argv from the manifest's player runnable.
    RUN: string;
  }
}
