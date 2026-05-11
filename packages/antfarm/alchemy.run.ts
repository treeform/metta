import alchemy from "alchemy";
import { Container } from "alchemy/cloudflare";
import { agentWorker } from "./agent-worker.ts";
import { recycleInstances, waitForRollout } from "./cf-containers.ts";
import { findBundle } from "./find-bundle.ts";
import { LoadedImage } from "./loaded-image.ts";
import type { Episode } from "./src/episode.api.ts";
import type { Game } from "./src/game.api.ts";
import type { Player } from "./src/player.api.ts";

const app = await alchemy("antfarm");

const LOG_URL = "https://antfarm-episode.malcolm-handley.workers.dev/log";

async function registerGame(name: string, dockerImage: string) {
  const container = await Container<Game.Api>(`${name}-container`, {
    className: "GameImpl",
    image: await LoadedImage(`${name}-image`, { tarball: dockerImage }),
    tag: "v1.11.0",
    instanceType: "dev",
    maxInstances: 20,
    rollout: { strategy: "immediate" },
  });
  const worker = await agentWorker<Game.Env>()(name, {
    name: name,
    entrypoint: findBundle("game-bundle"),
    noBundle: true,
    logpush: true,
    compatibilityDate: "2025-04-01",
    compatibilityFlags: ["nodejs_compat", "nodejs_compat_populate_process_env"],
    bindings: { Game: container, LOG_URL },
  });
  return { name, worker, containerName: container.name! };
}

async function registerPlayer(
  name: string,
  dockerImage: string,
  extraBindings: Record<string, string> = {},
) {
  const container = await Container<Player.Api>(`${name}-container`, {
    className: "PlayerImpl",
    image: await LoadedImage(`${name}-image`, { tarball: dockerImage }),
    tag: "v1.11.0",
    instanceType: "dev",
    maxInstances: 20,
    rollout: { strategy: "immediate" },
  });
  const worker = await agentWorker<Player.Env>()(name, {
    name: name,
    entrypoint: findBundle("player-bundle"),
    noBundle: true,
    logpush: true,
    compatibilityDate: "2025-04-01",
    compatibilityFlags: ["nodejs_compat", "nodejs_compat_populate_process_env"],
    bindings: { Player: container, LOG_URL, BIN: name, ...extraBindings },
  });
  return { name, worker, containerName: container.name! };
}

export const episode = await agentWorker<Episode.Env>()("episode", {
  name: "antfarm-episode",
  entrypoint: findBundle("episode-bundle"),
  noBundle: true,
  logpush: true,
  compatibilityDate: "2025-04-01",
  // global_fetch_strictly_public makes Episode's fetch() to game/player
  // workers route through the public edge instead of CF's recursive-
  // subrequest detection blocking it (error 1042).
  compatibilityFlags: [
    "nodejs_compat",
    "nodejs_compat_populate_process_env",
    "global_fetch_strictly_public",
  ],
  bindings: {},
});

const dockerDirPath = "/nix/store/xaq8mdkwndm3vpnrgp0994vzr0bk8vxm-bitworld-docker-images";
const openaiKey = process.env.OPENAI_KEY;
if (!openaiKey) throw new Error("OPENAI_KEY must be set to deploy italkalot");
const games = await Promise.all([registerGame("among-them", `${dockerDirPath}/among_them.tar.gz`)]);
const players = await Promise.all([
  registerPlayer("nottoodumb", `${dockerDirPath}/nottoodumb.tar.gz`),
  registerPlayer("italkalot", `${dockerDirPath}/italkalot.tar.gz`, { OPENAI_KEY: openaiKey }),
  registerPlayer("ivotewell", `${dockerDirPath}/ivotewell.tar.gz`),
]);

console.log("");
console.log("Endpoints:");
console.log(`  Episode (POST to start a game): ${episode.url}/games`);
console.log(`Games`);
for (const game of games) console.log(`  ${game.worker.url}`);
console.log(`Players`);
for (const player of players) console.log(`  ${player.worker.url}`);
console.log("");

await app.finalize();

const containerNames = [
  ...games.map((g) => g.containerName),
  ...players.map((p) => p.containerName),
];
await Promise.all(containerNames.map((n) => waitForRollout(n)));
await Promise.all(containerNames.map((n) => recycleInstances(n)));
