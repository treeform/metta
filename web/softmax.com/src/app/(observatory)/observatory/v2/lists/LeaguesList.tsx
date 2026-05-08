"use client";

import { useMemo, useState } from "react";

import type { DivisionPublic, GamePublic } from "@observatory/lib/api";

import { GameFilterBar } from "../components/GameFilterBar";
import { LeagueCard } from "../components/LeagueCard";
import { useGameColorMap, GAME_COLORS } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type GameGroup = {
  game: GamePublic;
  leagues: ReturnType<typeof useV2Explorer>["data"]["leagues"];
  color: string;
};

type League = ReturnType<typeof useV2Explorer>["data"]["leagues"][number];

function compareLeaguesNewestFirst(a: League, b: League) {
  const createdAtDiff =
    new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  if (createdAtDiff !== 0) return createdAtDiff;
  return a.name.localeCompare(b.name);
}

export function LeaguesList() {
  const { data, setDetailView } = useV2Explorer();
  const [selectedGameId, setSelectedGameId] = useState<string | null>(null);

  const divisionsByLeague = useMemo(() => {
    const map = new Map<string, DivisionPublic[]>();
    for (const d of data.divisions) {
      const arr = map.get(d.league.id) ?? [];
      arr.push(d);
      map.set(d.league.id, arr);
    }
    for (const arr of map.values()) arr.sort((a, b) => a.level - b.level);
    return map;
  }, [data.divisions]);

  const sortedGames = useMemo(
    () =>
      [...data.games]
        .filter((g) => data.leagues.some((l) => l.game.id === g.id))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [data.games, data.leagues],
  );

  const gameColorMap = useGameColorMap(data.games);

  const grouped = useMemo<GameGroup[]>(() => {
    const leagues = data.leagues
      .filter((l) => !selectedGameId || l.game.id === selectedGameId)
      .sort(compareLeaguesNewestFirst);

    const groups: GameGroup[] = [];
    const seen = new Set<string>();
    for (const l of leagues) {
      if (!seen.has(l.game.id)) {
        seen.add(l.game.id);
        const game = data.games.find((g) => g.id === l.game.id);
        if (game) {
          groups.push({
            game,
            leagues: leagues.filter((ll) => ll.game.id === game.id),
            color: gameColorMap.get(game.id) ?? GAME_COLORS[0],
          });
        }
      }
    }
    return groups;
  }, [data.leagues, data.games, selectedGameId, gameColorMap]);

  if (grouped.length === 0 && !selectedGameId) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
        No leagues yet.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <GameFilterBar
        games={sortedGames}
        selectedGameId={selectedGameId}
        onSelect={setSelectedGameId}
        gameColorMap={gameColorMap}
      />

      {grouped.length === 0 ? (
        <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
          No leagues for this game.
        </div>
      ) : (
        <div className="max-w-[640px] space-y-6">
          {grouped.map((group) =>
            group.leagues.map((l) => (
              <div key={l.id}>
                <LeagueCard
                  league={l}
                  divisions={divisionsByLeague.get(l.id) ?? []}
                  onOpenLeague={() =>
                    setDetailView({ type: "league", id: l.id })
                  }
                  onOpenDivision={(id) =>
                    setDetailView({ type: "division", id })
                  }
                  gameColor={group.color}
                  barColor={group.color}
                />
              </div>
            )),
          )}
        </div>
      )}
    </div>
  );
}
