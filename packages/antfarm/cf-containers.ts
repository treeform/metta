/**
 * Helpers for managing Cloudflare Container applications via the public API,
 * for use from alchemy.run.ts after alchemy has finished provisioning.
 */

interface CFInstanceHealth {
  active?: number;
  assigned?: number;
  healthy?: number;
  stopped?: number;
  failed?: number;
  scheduling?: number;
  starting?: number;
}

interface CfApiCtx {
  base: string;
  headers: Record<string, string>;
}

function cfApiCtx(): CfApiCtx {
  const accountId = process.env.CLOUDFLARE_ACCOUNT_ID;
  const apiToken = process.env.CLOUDFLARE_API_TOKEN;
  if (!accountId || !apiToken) {
    throw new Error("CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN must be set");
  }
  return {
    base: `https://api.cloudflare.com/client/v4/accounts/${accountId}/containers/applications`,
    headers: {
      Authorization: `Bearer ${apiToken}`,
      "Content-Type": "application/json",
    },
  };
}

async function findAppByName(
  ctx: CfApiCtx,
  appName: string,
): Promise<{ id: string; name: string }> {
  const res = await fetch(ctx.base, { headers: ctx.headers });
  const body = (await res.json()) as {
    result: Array<{ id: string; name: string }>;
  };
  const app = body.result.find((a) => a.name === appName);
  if (!app) throw new Error(`Container application ${appName} not found`);
  return app;
}

/**
 * Polls the named container application until at least one healthy or active
 * instance exists with no failures. Throws on timeout.
 */
export async function waitForRollout(appName: string, timeoutMs = 5 * 60 * 1000): Promise<void> {
  const ctx = cfApiCtx();
  const app = await findAppByName(ctx, appName);

  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const res = await fetch(`${ctx.base}/${app.id}`, { headers: ctx.headers });
    const body = (await res.json()) as {
      result: { health?: { instances?: CFInstanceHealth } } | null;
    };
    const h = body.result?.health?.instances;
    if (h) {
      const ready = (h.healthy ?? 0) >= 1 || (h.active ?? 0) >= 1;
      if (ready && (h.failed ?? 0) === 0) {
        console.log(`${appName}: rollout complete`);
        return;
      }
      console.log(
        `${appName}: starting=${h.starting ?? 0} scheduling=${h.scheduling ?? 0} healthy=${h.healthy ?? 0} active=${h.active ?? 0} failed=${h.failed ?? 0}`,
      );
    } else {
      console.log(`${appName}: health unavailable, retrying`);
    }
    await new Promise((r) => setTimeout(r, 5000));
  }
  throw new Error(`Timed out waiting for ${appName} rollout to complete`);
}

/**
 * Trigger an immediate rollout on the given container application using its
 * existing configuration. Cloudflare Containers respond by killing all running
 * instances and respinning fresh ones — so the next request to a DO that
 * already had a container running gets a brand new container with whatever
 * entrypoint our latest worker code constructs.
 */
export async function recycleInstances(appName: string): Promise<void> {
  const ctx = cfApiCtx();
  const app = await findAppByName(ctx, appName);

  const appRes = await fetch(`${ctx.base}/${app.id}`, { headers: ctx.headers });
  const appBody = (await appRes.json()) as {
    result: { configuration: unknown };
  };

  const rolloutRes = await fetch(`${ctx.base}/${app.id}/rollouts`, {
    method: "POST",
    headers: ctx.headers,
    body: JSON.stringify({
      description: "Recycle on deploy",
      strategy: "rolling",
      kind: "full_auto",
      step_percentage: 100,
      target_configuration: appBody.result.configuration,
    }),
  });
  if (!rolloutRes.ok) {
    const err = await rolloutRes.text();
    throw new Error(`Failed to recycle ${appName}: ${err}`);
  }
  console.log(`${appName}: instances recycled`);
}
