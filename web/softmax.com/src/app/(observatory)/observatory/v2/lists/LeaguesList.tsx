"use client";

import { useMemo, useState } from "react";

import type { DivisionPublic } from "@observatory/lib/api";

import { GameFilterBar } from "../components/GameFilterBar";
import { LeagueCard } from "../components/LeagueCard";
import { useV2Explorer } from "../V2ExplorerContext";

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

  const filteredLeagues = useMemo(
    () =>
      data.leagues
        .filter((l) => !selectedGameId || l.game.id === selectedGameId)
        .sort((a, b) => a.name.localeCompare(b.name)),
    [data.leagues, selectedGameId],
  );

  if (filteredLeagues.length === 0 && !selectedGameId) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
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
      />

      {filteredLeagues.length === 0 ? (
        <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No leagues for this game.
        </div>
      ) : (
        <div>
          {filteredLeagues.map((l) => (
            <LeagueCard
              key={l.id}
              league={l}
              divisions={divisionsByLeague.get(l.id) ?? []}
              onOpenLeague={() => setDetailView({ type: "league", id: l.id })}
              onOpenDivision={(id) => setDetailView({ type: "division", id })}
            />
          ))}
        </div>
      )}
    </div>
  );
}
