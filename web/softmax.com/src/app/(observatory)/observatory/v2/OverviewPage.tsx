"use client";

import { useMemo } from "react";

import type {
  DivisionPublic,
  GamePublic,
  LeaguePublic,
  ModPublic,
} from "@observatory/lib/api";

import { Eyebrow } from "./components/primitives";
import { useV2Explorer } from "./V2ExplorerContext";

type LeagueNode = {
  league: LeaguePublic;
  divisions: DivisionPublic[];
};

type ModNode = {
  mod: ModPublic;
  leagues: LeagueNode[];
};

type GameNode = {
  game: GamePublic;
  mods: ModNode[];
};

function buildTree(
  games: GamePublic[],
  mods: ModPublic[],
  leagues: LeaguePublic[],
  divisions: DivisionPublic[],
): GameNode[] {
  const divisionsByLeague = new Map<string, DivisionPublic[]>();
  for (const d of divisions) {
    const arr = divisionsByLeague.get(d.league.id) ?? [];
    arr.push(d);
    divisionsByLeague.set(d.league.id, arr);
  }
  for (const arr of divisionsByLeague.values()) {
    arr.sort((a, b) => a.level - b.level);
  }

  const leaguesByMod = new Map<string, LeaguePublic[]>();
  for (const l of leagues) {
    const arr = leaguesByMod.get(l.mod.id) ?? [];
    arr.push(l);
    leaguesByMod.set(l.mod.id, arr);
  }

  const modsByGame = new Map<string, ModPublic[]>();
  for (const m of mods) {
    const arr = modsByGame.get(m.game.id) ?? [];
    arr.push(m);
    modsByGame.set(m.game.id, arr);
  }

  return games
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name))
    .map<GameNode>((game) => ({
      game,
      mods: (modsByGame.get(game.id) ?? [])
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name))
        .map<ModNode>((mod) => ({
          mod,
          leagues: (leaguesByMod.get(mod.id) ?? [])
            .slice()
            .sort((a, b) => a.name.localeCompare(b.name))
            .map<LeagueNode>((league) => ({
              league,
              divisions: divisionsByLeague.get(league.id) ?? [],
            })),
        })),
    }));
}

export function OverviewPage() {
  const { data, setActiveTab, setDetailView } = useV2Explorer();
  const tree = useMemo(
    () => buildTree(data.games, data.mods, data.leagues, data.divisions),
    [data.games, data.mods, data.leagues, data.divisions],
  );

  function goto(detail: {
    type: "game" | "mod" | "league" | "division";
    id: string;
  }) {
    const tabMap = {
      game: "leagues",
      mod: "leagues",
      league: "leagues",
      division: "leagues",
    } as const;
    setActiveTab(tabMap[detail.type]);
    setDetailView(detail);
  }

  return (
    <div className="card p-6">
      <Eyebrow>Hierarchy</Eyebrow>
      <div
        className="mt-4 text-[12.5px] leading-[1.9] text-[var(--fg)]"
        style={{ fontFamily: "var(--font-mono)" }}
      >
        {tree.length === 0 ? (
          <div className="text-[13px] text-[var(--text-muted)] italic">
            No games yet.
          </div>
        ) : (
          tree.map((g) => (
            <div key={g.game.id}>
              <div>
                ◆{""}
                <button
                  type="button"
                  onClick={() => goto({ type: "game", id: g.game.id })}
                  className="link-ink text-[14px] font-semibold hover:underline"
                >
                  {g.game.name}
                </button>
              </div>
              {g.mods.map((m) => (
                <div key={m.mod.id}>
                  <div className="pl-5">
                    ⬢{""}
                    <button
                      type="button"
                      onClick={() => goto({ type: "mod", id: m.mod.id })}
                      className="link-ink hover:underline"
                    >
                      {m.mod.name}
                    </button>
                    {""}
                    <span className="text-[var(--fg-muted)]">— mod</span>
                  </div>
                  {m.leagues.map((l) => (
                    <div key={l.league.id}>
                      <div className="pl-10">
                        ▥{""}
                        <button
                          type="button"
                          onClick={() =>
                            goto({ type: "league", id: l.league.id })
                          }
                          className="link-ink hover:underline"
                        >
                          {l.league.name}
                        </button>
                        {""}
                        <span className="text-[var(--fg-muted)]">— league</span>
                      </div>
                      {l.divisions.length > 0 ? (
                        <div className="pl-16">
                          ⇅{""}
                          {l.divisions.map((d, i) => (
                            <span key={d.id}>
                              <button
                                type="button"
                                onClick={() =>
                                  goto({ type: "division", id: d.id })
                                }
                                className="link-ink hover:underline"
                              >
                                {d.name}
                              </button>
                              {i < l.divisions.length - 1 ? " ·" : null}
                            </span>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
