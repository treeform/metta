"use client";

import { useMemo } from "react";

import type {
  DivisionPublic,
  LeaguePublic,
  CompetitionEventPublic,
} from "@observatory/lib/api";

import {
  canonicalCoworldIdForGame,
  coworldKeyForGame,
  coworldNameForGame,
} from "./canonicalCoworld";
import { Eyebrow } from "./components/primitives";
import { formatCompetitionEventSummary, formatDate } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";
import type { V2ExplorerData } from "./types";

type LeagueNode = {
  league: LeaguePublic;
  divisions: DivisionPublic[];
};

type CoworldNode = {
  key: string;
  name: string;
  coworldId: string | null;
  leagues: LeagueNode[];
};

function buildTree(
  data: Pick<V2ExplorerData, "games">,
  leagues: LeaguePublic[],
  divisions: DivisionPublic[],
): CoworldNode[] {
  const divisionsByLeague = new Map<string, DivisionPublic[]>();
  for (const d of divisions) {
    const arr = divisionsByLeague.get(d.league.id) ?? [];
    arr.push(d);
    divisionsByLeague.set(d.league.id, arr);
  }
  for (const arr of divisionsByLeague.values()) {
    arr.sort((a, b) => a.level - b.level);
  }

  const coworlds = new Map<string, CoworldNode>();
  for (const league of leagues) {
    const key = coworldKeyForGame(data, league.game);
    const coworld = coworlds.get(key);
    if (coworld) {
      coworld.leagues.push({
        league,
        divisions: divisionsByLeague.get(league.id) ?? [],
      });
    } else {
      coworlds.set(key, {
        key,
        name: coworldNameForGame(data, league.game),
        coworldId: canonicalCoworldIdForGame(data, league.game),
        leagues: [
          {
            league,
            divisions: divisionsByLeague.get(league.id) ?? [],
          },
        ],
      });
    }
  }

  return [...coworlds.values()]
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((coworld) => ({
      ...coworld,
      leagues: coworld.leagues
        .slice()
        .sort((a, b) => a.league.name.localeCompare(b.league.name)),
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
    () => buildTree({ games: data.games }, data.leagues, data.divisions),
    [data.games, data.leagues, data.divisions],
  );

  function goto(detail: {
    type: "coworld" | "league" | "division";
    id: string;
  }) {
    const tabMap = {
      coworld: "uploads",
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
              No coworlds yet.
            </div>
          ) : (
            tree.map((coworld) => {
              const coworldId = coworld.coworldId;
              return (
                <div key={coworld.key}>
                  <div>
                    +{""}
                    {coworldId ? (
                      <button
                        type="button"
                        onClick={() => goto({ type: "coworld", id: coworldId })}
                        className="link-ink text-[14px] font-semibold hover:underline"
                      >
                        {coworld.name}
                      </button>
                    ) : (
                      <span className="text-[14px] font-semibold">
                        {coworld.name}
                      </span>
                    )}
                  </div>
                  {coworld.leagues.map((l) => (
                    <div key={l.league.id}>
                      <div className="pl-5">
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
                        <span className="text-[var(--fg-muted)]">- league</span>
                      </div>
                      {l.divisions.length > 0 ? (
                        <div className="pl-10">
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
              );
            })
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
