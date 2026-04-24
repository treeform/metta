"use client";

import { useMemo } from "react";

import type { DivisionPublic, ModPublic } from "@observatory/lib/api";

import { DetailHeader } from "../components/DetailHeader";
import { LeagueCard } from "../components/LeagueCard";
import { Eyebrow } from "../components/primitives";
import { formatDate } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function GameDetail({ gameId }: { gameId: string }) {
  const { data, refreshData, setDetailView } = useV2Explorer();
  const game = data.games.find((g) => g.id === gameId);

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

  return (
    <div className="space-y-6">
      <DetailHeader
        title={game.name}
        subtitle={
          <>
            {game.slug} · owner {game.owner_user_id} · created{" "}
            {formatDate(game.created_at)}
          </>
        }
      />

      <section>
        <div className="mb-3">
          <Eyebrow>Leagues ({leagues.length})</Eyebrow>
        </div>
        {leagues.length === 0 ? (
          <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
            No leagues for this game.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            {leagues.map((l) => (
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
        )}
      </section>

      <section>
        <div className="mb-3">
          <Eyebrow>Mods ({mods.length})</Eyebrow>
        </div>
        {mods.length === 0 ? (
          <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
            No mods for this game.
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-5">
            {mods.map((m) => (
              <ModCard
                key={m.id}
                mod={m}
                onClick={() => setDetailView({ type: "mod", id: m.id })}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function ModCard({ mod, onClick }: { mod: ModPublic; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="card p-5 text-left transition-colors hover:border-[var(--border-strong)]"
    >
      <Eyebrow tone="accent">Mod</Eyebrow>
      <div className="mt-1 text-[18px] leading-tight text-[var(--ink)]">
        {mod.name}
      </div>
      <div
        className="text-[11.5px] text-[var(--fg-muted)]"
        style={{ fontFamily: "var(--font-mono)" }}
      >
        {mod.slug}
      </div>
      {mod.description ? (
        <p className="mt-2 text-[13px] text-[var(--text-muted)] italic">
          {mod.description}
        </p>
      ) : null}
      <div className="mt-3 border-t border-[var(--border)] pt-3 text-[11.5px] text-[var(--fg-muted)]">
        Created {formatDate(mod.created_at)}
      </div>
    </button>
  );
}
