"use client";

import { useMemo } from "react";

import type {
  DivisionPublic,
  GamePublic,
  LeaguePublic,
} from "@observatory/lib/api";

import { LeagueCard } from "../components/LeagueCard";
import { Eyebrow } from "../components/primitives";
import { useV2Explorer } from "../V2ExplorerContext";

type GameGroup = {
  game: GamePublic;
  leagues: LeaguePublic[];
};

export function LeaguesList() {
  const { data, refreshData, setDetailView } = useV2Explorer();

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

  const grouped = useMemo<GameGroup[]>(() => {
    const leaguesByGame = new Map<string, LeaguePublic[]>();
    for (const l of data.leagues) {
      const arr = leaguesByGame.get(l.game.id) ?? [];
      arr.push(l);
      leaguesByGame.set(l.game.id, arr);
    }
    for (const arr of leaguesByGame.values()) {
      arr.sort((a, b) => a.name.localeCompare(b.name));
    }
    return data.games
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name))
      .filter((g) => (leaguesByGame.get(g.id) ?? []).length > 0)
      .map((g) => ({
        game: g,
        leagues: leaguesByGame.get(g.id) ?? [],
      }));
  }, [data.games, data.leagues]);

  if (grouped.length === 0) {
    return (
      <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
        No leagues yet.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {grouped.map((group) => (
        <section key={group.game.id}>
          <div className="mb-3 flex items-end justify-between gap-4">
            <div>
              <Eyebrow tone="accent">Game</Eyebrow>
              <button
                type="button"
                onClick={() =>
                  setDetailView({ type: "game", id: group.game.id })
                }
                className="mt-1 block text-left text-[22px] leading-tight text-[var(--ink)] hover:underline"
              >
                {group.game.name}
              </button>
              {group.game.description ? (
                <p className="mt-1 max-w-[640px] text-[13px] text-[var(--text-muted)] italic">
                  {group.game.description}
                </p>
              ) : null}
            </div>
            <span className="text-[11.5px] text-[var(--fg-muted)]">
              {group.leagues.length} league
              {group.leagues.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            {group.leagues.map((l) => (
              <LeagueCard
                key={l.id}
                league={l}
                divisions={divisionsByLeague.get(l.id) ?? []}
                onOpenLeague={() => setDetailView({ type: "league", id: l.id })}
                onOpenDivision={(id) => setDetailView({ type: "division", id })}
                onSubmitted={() => void refreshData()}
              />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
