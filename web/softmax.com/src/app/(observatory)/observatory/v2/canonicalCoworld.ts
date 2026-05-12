import type { GamePublic } from "@observatory/lib/api";

import type { V2ExplorerData } from "./types";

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
