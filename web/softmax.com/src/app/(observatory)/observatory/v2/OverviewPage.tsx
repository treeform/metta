"use client";

import { useMemo } from "react";

import type {
  DivisionPublic,
  GamePublic,
  LeaguePublic,
  ModPublic,
  CompetitionEventPublic,
} from "@observatory/lib/api";

import { Eyebrow } from "./components/primitives";
import { formatCompetitionEventSummary, formatDate } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";

type LeagueNode = {
  league: LeaguePublic;
  divisions: DivisionPublic[];
};

type ModNode = {
  id: string;
  name: string;
  mod: ModPublic | null;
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
    const key = l.mod?.id ?? `coworld:${l.coworld_name ?? l.id}`;
    const arr = leaguesByMod.get(key) ?? [];
    arr.push(l);
    leaguesByMod.set(key, arr);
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
      mods: [
        ...(modsByGame.get(game.id) ?? []).map<ModNode>((mod) => ({
          id: mod.id,
          name: mod.name,
          mod,
          leagues: (leaguesByMod.get(mod.id) ?? [])
            .slice()
            .sort((a, b) => a.name.localeCompare(b.name))
            .map<LeagueNode>((league) => ({
              league,
              divisions: divisionsByLeague.get(league.id) ?? [],
            })),
        })),
        ...leagues
          .filter((league) => league.game.id === game.id && league.mod == null)
          .map<ModNode>((league) => ({
            id: `coworld:${league.coworld_name ?? league.id}`,
            name: league.coworld_name ?? league.game.name,
            mod: null,
            leagues: [
              {
                league,
                divisions: divisionsByLeague.get(league.id) ?? [],
              },
            ],
          })),
      ]
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name))
        .filter((mod) => mod.leagues.length > 0 || mod.mod !== null),
    }));
}

type RoundCompletedPayload = Extract<
  CompetitionEventPublic["payload"],
  { ranking_shifts: unknown[] }
>;
type RankingShift = RoundCompletedPayload["ranking_shifts"][number];

function roundCompletedPayload(
  event: CompetitionEventPublic,
): RoundCompletedPayload | null {
  return "ranking_shifts" in event.payload ? event.payload : null;
}

function shiftLabel(shift: RankingShift): string {
  if (shift.previous_rank == null) return `entered at #${shift.current_rank}`;
  const delta = shift.rank_delta ?? 0;
  if (delta > 0) return `moved up ${delta} to #${shift.current_rank}`;
  if (delta < 0) return `dropped ${Math.abs(delta)} to #${shift.current_rank}`;
  return `held #${shift.current_rank}`;
}

function NewsFeed({
  events,
  onOpenRound,
}: {
  events: CompetitionEventPublic[];
  onOpenRound: (roundId: string) => void;
}) {
  return (
    <div className="card p-6">
      <div className="flex items-baseline justify-between gap-3">
        <Eyebrow>Feed</Eyebrow>
        <span className="text-[11px] text-[var(--fg-subtle)]">
          {events.length} recent
        </span>
      </div>
      <div className="mt-4 divide-y divide-[var(--border)]">
        {events.length === 0 ? (
          <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
            No events yet.
          </div>
        ) : (
          events.map((event) => {
            const payload = roundCompletedPayload(event);
            const shifts = payload?.ranking_shifts.slice(0, 4) ?? [];
            const content = (
              <>
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="text-[15px] leading-snug font-semibold text-[var(--ink)]">
                      {event.headline}
                    </div>
                    <div className="mt-1 text-[12.5px] text-[var(--fg-muted)]">
                      {formatCompetitionEventSummary(event)}
                    </div>
                  </div>
                  <div className="shrink-0 text-right text-[11px] text-[var(--fg-subtle)]">
                    {formatDate(event.created_at)}
                  </div>
                </div>
                {shifts.length > 0 ? (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {shifts.map((shift) => (
                      <span
                        key={shift.player_id}
                        className="rounded-[3px] border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1 text-[11px] text-[var(--fg-muted)]"
                      >
                        <span className="text-[var(--ink)]">
                          {shift.player_name ?? shift.player_id}
                        </span>{" "}
                        {shiftLabel(shift)}
                      </span>
                    ))}
                    {payload &&
                    payload.ranking_shifts.length > shifts.length ? (
                      <span className="px-1 py-1 text-[11px] text-[var(--fg-subtle)]">
                        +{payload.ranking_shifts.length - shifts.length}
                      </span>
                    ) : null}
                  </div>
                ) : null}
              </>
            );
            if (event.round_id) {
              return (
                <button
                  key={event.id}
                  type="button"
                  onClick={() => onOpenRound(event.round_id!)}
                  className="block w-full py-4 text-left first:pt-0 last:pb-0 hover:bg-[rgba(14,39,88,0.03)]"
                >
                  {content}
                </button>
              );
            }
            return (
              <div key={event.id} className="py-4 first:pt-0 last:pb-0">
                {content}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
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
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(360px,0.72fr)]">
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
                  +{""}
                  <button
                    type="button"
                    onClick={() => goto({ type: "game", id: g.game.id })}
                    className="link-ink text-[14px] font-semibold hover:underline"
                  >
                    {g.game.name}
                  </button>
                </div>
                {g.mods.map((m) => (
                  <div key={m.id}>
                    <div className="pl-5">
                      -{""}
                      {m.mod ? (
                        <button
                          type="button"
                          onClick={() => goto({ type: "mod", id: m.mod!.id })}
                          className="link-ink hover:underline"
                        >
                          {m.name}
                        </button>
                      ) : (
                        <span>{m.name}</span>
                      )}
                      {""}
                      <span className="text-[var(--fg-muted)]">
                        - {m.mod ? "mod" : "coworld"}
                      </span>
                    </div>
                    {m.leagues.map((l) => (
                      <div key={l.league.id}>
                        <div className="pl-10">
                          -{""}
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
                          <span className="text-[var(--fg-muted)]">
                            - league
                          </span>
                        </div>
                        {l.divisions.length > 0 ? (
                          <div className="pl-16">
                            -{""}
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
                                {i < l.divisions.length - 1 ? " /" : null}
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
      <NewsFeed
        events={data.events}
        onOpenRound={(id) => {
          setActiveTab("rounds");
          setDetailView({ type: "round", id });
        }}
      />
    </div>
  );
}
