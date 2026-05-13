import type { GamePublic } from "@observatory/lib/api";

import type { V2ExplorerData } from "./types";

type CoworldGameRef = Pick<
  GamePublic,
  "id" | "name" | "coworld_id" | "coworld_name"
>;

export function canonicalCoworldIdForGame(
  data: Pick<V2ExplorerData, "games">,
  game: Pick<GamePublic, "id" | "coworld_id">,
): string | null {
  return (
    game.coworld_id ??
    data.games.find((candidate) => candidate.id === game.id)?.coworld_id ??
    null
  );
}

export function coworldNameForGame(
  data: Pick<V2ExplorerData, "games">,
  game: CoworldGameRef,
): string {
  const canonicalGame = data.games.find(
    (candidate) => candidate.id === game.id,
  );
  return canonicalGame?.coworld_name ?? game.coworld_name ?? game.name;
}

export function coworldKeyForGame(
  data: Pick<V2ExplorerData, "games">,
  game: CoworldGameRef,
): string {
  return (
    canonicalCoworldIdForGame(data, game) ?? coworldNameForGame(data, game)
  );
}
