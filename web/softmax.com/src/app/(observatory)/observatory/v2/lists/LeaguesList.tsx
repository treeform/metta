"use client";

import { useMemo, useState } from "react";

import type { DivisionPublic } from "@observatory/lib/api";

import { CoworldFilterBar } from "../components/CoworldFilterBar";
import { LeagueCard } from "../components/LeagueCard";
import { findGameOfWeekLeague, GAME_OF_WEEK_LABEL } from "../gameOfWeek";
import { coworldKeyForGame, coworldNameForGame } from "../canonicalCoworld";
import { useGameColorMap, GAME_COLORS } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type CoworldGroup = {
  key: string;
  name: string;
  description?: string | null;
  leagues: ReturnType<typeof useV2Explorer>["data"]["leagues"];
  color: string;
};

type CoworldFilter = {
  id: string;
  name: string;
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
  const [selectedCoworldId, setSelectedCoworldId] = useState<string | null>(
    null,
  );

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

  const gameColorMap = useGameColorMap(data.games);

  const coworldFilters = useMemo<CoworldFilter[]>(() => {
    const filters = new Map<string, CoworldFilter>();
    for (const league of data.leagues) {
      const id = coworldKeyForGame(data, league.game);
      if (filters.has(id)) continue;
      filters.set(id, {
        id,
        name: coworldNameForGame(data, league.game),
        color: gameColorMap.get(league.game.id) ?? GAME_COLORS[0],
      });
    }
    return [...filters.values()].sort((a, b) => a.name.localeCompare(b.name));
  }, [data, gameColorMap]);

  const pinnedLeague = useMemo(
    () => findGameOfWeekLeague(data.leagues),
    [data.leagues],
  );

  const pinnedLeagues = useMemo(() => {
    if (!pinnedLeague) return [];
    return [pinnedLeague];
  }, [pinnedLeague]);

  const grouped = useMemo<CoworldGroup[]>(() => {
    const leagues = data.leagues
      .filter((l) => {
        const coworldId = coworldKeyForGame(data, l.game);
        return !selectedCoworldId || coworldId === selectedCoworldId;
      })
      .filter((l) => selectedCoworldId || l.id !== pinnedLeague?.id)
      .sort(compareLeaguesNewestFirst);

    const groups = new Map<string, CoworldGroup>();
    for (const league of leagues) {
      const key = coworldKeyForGame(data, league.game);
      const group = groups.get(key);
      if (group) {
        group.leagues.push(league);
      } else {
        groups.set(key, {
          key,
          name: coworldNameForGame(data, league.game),
          description: league.game.description,
          leagues: [league],
          color: gameColorMap.get(league.game.id) ?? GAME_COLORS[0],
        });
      }
    }
    return [...groups.values()].sort((a, b) => a.name.localeCompare(b.name));
  }, [data, selectedCoworldId, pinnedLeague, gameColorMap]);
  const showingPinnedCoworld =
    !selectedCoworldId && !!pinnedLeague && pinnedLeagues.length > 0;
  const pinnedCoworldName = pinnedLeague
    ? coworldNameForGame(data, pinnedLeague.game)
    : null;

  if (grouped.length === 0 && !selectedCoworldId && !showingPinnedCoworld) {
    return (
      <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
        No leagues yet.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <CoworldFilterBar
        coworlds={coworldFilters}
        selectedCoworldId={selectedCoworldId}
        onSelect={setSelectedCoworldId}
      />

      {showingPinnedCoworld && pinnedCoworldName ? (
        <PinnedCoworldOfTheWeek
          coworldName={pinnedCoworldName}
          coworldDescription={pinnedLeague.game.description}
          leagues={pinnedLeagues}
          divisionsByLeague={divisionsByLeague}
          color={gameColorMap.get(pinnedLeague.game.id) ?? GAME_COLORS[0]}
          onOpenLeague={(id) => setDetailView({ type: "league", id })}
          onOpenDivision={(id) => setDetailView({ type: "division", id })}
        />
      ) : null}

      {grouped.length > 0 ? (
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
      ) : !showingPinnedCoworld ? (
        <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
          No leagues for this coworld.
        </div>
      ) : null}
    </div>
  );
}

function PinnedCoworldOfTheWeek({
  coworldName,
  coworldDescription,
  leagues,
  divisionsByLeague,
  color,
  onOpenLeague,
  onOpenDivision,
}: {
  coworldName: string;
  coworldDescription?: string | null;
  leagues: League[];
  divisionsByLeague: Map<string, DivisionPublic[]>;
  color: string;
  onOpenLeague: (id: string) => void;
  onOpenDivision: (id: string) => void;
}) {
  return (
    <section
      className="max-w-[720px] border-l-[3px] px-5 py-4"
      style={{ borderColor: color }}
    >
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <div className="eyebrow text-[var(--accent-strong)]">
            {GAME_OF_WEEK_LABEL}
          </div>
          <h2 className="mt-1 text-[26px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
            {coworldName}
          </h2>
          {coworldDescription ? (
            <p className="mt-1 max-w-[560px] text-[13px] text-[var(--text-muted)] italic">
              {coworldDescription}
            </p>
          ) : null}
        </div>
        <span className="text-[11.5px] text-[var(--fg-muted)]">
          {leagues.length} active {leagues.length === 1 ? "league" : "leagues"}
        </span>
      </div>
      <div className="space-y-4">
        {leagues.map((league) => (
          <LeagueCard
            key={league.id}
            league={league}
            divisions={divisionsByLeague.get(league.id) ?? []}
            onOpenLeague={() => onOpenLeague(league.id)}
            onOpenDivision={onOpenDivision}
            gameColor={color}
            barColor={color}
          />
        ))}
      </div>
    </section>
  );
}
