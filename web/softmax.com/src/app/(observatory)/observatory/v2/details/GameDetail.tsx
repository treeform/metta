"use client";

import { useMemo } from "react";

import type { DivisionPublic, ModPublic } from "@observatory/lib/api";

import { DetailHeader } from "../components/DetailHeader";
import { LeagueCard } from "../components/LeagueCard";
import { useGameColorMap } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function GameDetail({ gameId }: { gameId: string }) {
  const { data, setDetailView, setActiveTab } = useV2Explorer();
  const game = data.games.find((g) => g.id === gameId);
  const gameColorMap = useGameColorMap(data.games);

  const leagues = useMemo(
    () => (game ? data.leagues.filter((l) => l.game.id === game.id) : []),
    [data.leagues, game],
  );
  const mods = useMemo(
    () => (game ? data.mods.filter((m) => m.game.id === game.id) : []),
    [data.mods, game],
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

  if (!game) return null;

  const gameColor = gameColorMap.get(game.id) ?? "var(--game-1)";
  const modNames = mods.map((m) => m.name).join(", ");
  const subtitleParts = [
    `${leagues.length} league${leagues.length !== 1 ? "s" : ""}`,
    modNames,
  ].filter(Boolean);

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: "Leagues",
            onClick: () => {
              setDetailView(null);
              setActiveTab("leagues");
            },
          },
          { label: game.name },
        ]}
        title={game.name}
        subtitle={subtitleParts.join(" · ")}
      />

      {mods.length > 1 && (
        <div className="flex flex-wrap gap-3">
          {mods.map((m) => (
            <ModChip
              key={m.id}
              mod={m}
              onClick={() => setDetailView({ type: "mod", id: m.id })}
            />
          ))}
        </div>
      )}

      {leagues.length === 0 ? (
        <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
          No leagues for this game.
        </div>
      ) : (
        <div className="space-y-6">
          {leagues.map((l) => (
            <LeagueCard
              key={l.id}
              league={l}
              divisions={divisionsByLeague.get(l.id) ?? []}
              onOpenLeague={() => setDetailView({ type: "league", id: l.id })}
              onOpenDivision={(id) => setDetailView({ type: "division", id })}
              gameColor={gameColor}
              barColor={gameColor}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function ModChip({ mod, onClick }: { mod: ModPublic; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="text-[12px] font-semibold text-[var(--accent-strong)] hover:underline"
    >
      {mod.name}
      {mod.description && (
        <span className="ml-1.5 font-normal text-[var(--fg-muted)] italic">
          {mod.description}
        </span>
      )}
    </button>
  );
}
