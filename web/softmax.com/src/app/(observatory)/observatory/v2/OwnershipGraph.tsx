"use client";

import { StatusTag } from "./shared";
import type { DetailView, TabKey, V2ExplorerData } from "./types";

const ICONS = {
  game: "◆",
  league: "▥",
  division: "⇅",
  round: "⟳",
  pool: "▣",
  episode: "✦",
};

const LEVEL_COLORS = [
  { bg: "rgba(108, 92, 231, 0.14)", border: "#8f85ff", text: "#a29bfe" },
  { bg: "rgba(116, 185, 255, 0.14)", border: "#67adff", text: "#74b9ff" },
  { bg: "rgba(253, 203, 110, 0.14)", border: "#d9ad54", text: "#fdcb6e" },
  { bg: "rgba(0, 206, 201, 0.14)", border: "#00cec9", text: "#00cec9" },
  { bg: "rgba(162, 155, 254, 0.14)", border: "#a29bfe", text: "#a29bfe" },
  { bg: "rgba(253, 121, 168, 0.14)", border: "#fd79a8", text: "#fd79a8" },
];

const LEVELS = [
  { label: "Games", icon: ICONS.game, color: LEVEL_COLORS[0] },
  { label: "Leagues", icon: ICONS.league, color: LEVEL_COLORS[1] },
  { label: "Divisions", icon: ICONS.division, color: LEVEL_COLORS[2] },
  { label: "Rounds", icon: ICONS.round, color: LEVEL_COLORS[3] },
  { label: "Pools", icon: ICONS.pool, color: LEVEL_COLORS[4] },
  { label: "Episodes", icon: ICONS.episode, color: LEVEL_COLORS[5] },
];

function groupBy<T>(items: T[], key: (item: T) => string): Map<string, T[]> {
  const map = new Map<string, T[]>();
  for (const item of items) {
    const k = key(item);
    const list = map.get(k) ?? [];
    list.push(item);
    map.set(k, list);
  }
  return map;
}

function plural(n: number, singular: string, short?: string): string {
  const label = short ?? singular;
  return `${n} ${label}${n !== 1 ? "s" : ""}`;
}

export function OwnershipGraph({
  data,
  onNavigate,
}: {
  data: V2ExplorerData;
  onNavigate: (tab: TabKey, detail: DetailView | null) => void;
}) {
  const leaguesByGame = groupBy(data.leagues, (l) => l.game.id);
  const divisionsByLeague = groupBy(data.divisions, (d) => d.league.id);
  const roundsByDivision = groupBy(data.rounds, (r) => r.division.id);
  const poolsByRound = groupBy(
    data.pools.filter((p) => p.round_id),
    (p) => p.round_id!,
  );
  const episodesByPool = groupBy(
    data.episodeRequests.filter((er) => er.pool_id),
    (er) => er.pool_id!,
  );

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="mb-4 flex items-center gap-6 text-[12px] text-[var(--text-muted)]">
        {LEVELS.map((level) => (
          <span key={level.label} className="flex items-center gap-1.5">
            <span
              className="inline-block h-2.5 w-2.5 rounded-sm"
              style={{ background: level.color.border }}
            />
            {level.label}
          </span>
        ))}
      </div>

      {data.games.length === 0 ? (
        <div className="py-8 text-center text-sm text-[var(--text-muted)]">
          No games yet. Create a game to see the ownership graph.
        </div>
      ) : (
        <div className="space-y-3">
          {data.games.map((game) => {
            const leagues = leaguesByGame.get(game.id) ?? [];
            return (
              <div key={game.id}>
                <TreeNode
                  level={0}
                  icon={ICONS.game}
                  label={game.name}
                  count={plural(leagues.length, "league")}
                  onClick={() => onNavigate("games", null)}
                />
                {leagues.length > 0 && (
                  <TreeChildren>
                    {leagues.map((league) => {
                      const divisions = divisionsByLeague.get(league.id) ?? [];
                      return (
                        <div key={league.id}>
                          <TreeNode
                            level={1}
                            icon={ICONS.league}
                            label={league.name}
                            count={plural(divisions.length, "division", "div")}
                            onClick={() =>
                              onNavigate("leagues", {
                                type: "league",
                                id: league.id,
                              })
                            }
                          />
                          {divisions.length > 0 && (
                            <TreeChildren>
                              {divisions.map((division) => {
                                const rounds =
                                  roundsByDivision.get(division.id) ?? [];
                                return (
                                  <div key={division.id}>
                                    <TreeNode
                                      level={2}
                                      icon={ICONS.division}
                                      label={division.name}
                                      count={plural(rounds.length, "round")}
                                      onClick={() =>
                                        onNavigate("divisions", {
                                          type: "division",
                                          id: division.id,
                                        })
                                      }
                                    />
                                    {rounds.length > 0 && (
                                      <TreeChildren>
                                        {rounds.map((round) => {
                                          const pools =
                                            poolsByRound.get(round.id) ?? [];
                                          return (
                                            <div key={round.id}>
                                              <TreeNode
                                                level={3}
                                                icon={ICONS.round}
                                                label={`Round ${round.round_number}`}
                                                count={plural(
                                                  pools.length,
                                                  "pool",
                                                )}
                                                onClick={() =>
                                                  onNavigate("rounds", {
                                                    type: "round",
                                                    id: round.id,
                                                  })
                                                }
                                                extra={
                                                  <StatusTag
                                                    status={round.status}
                                                  />
                                                }
                                              />
                                              {pools.length > 0 && (
                                                <TreeChildren>
                                                  {pools.map((pool) => {
                                                    const episodes =
                                                      episodesByPool.get(
                                                        pool.id,
                                                      ) ?? [];
                                                    return (
                                                      <div key={pool.id}>
                                                        <TreeNode
                                                          level={4}
                                                          icon={ICONS.pool}
                                                          label={pool.label}
                                                          count={plural(
                                                            episodes.length,
                                                            "episode",
                                                            "ep",
                                                          )}
                                                          onClick={() =>
                                                            onNavigate(
                                                              "rounds",
                                                              {
                                                                type: "pool",
                                                                id: pool.id,
                                                              },
                                                            )
                                                          }
                                                          extra={
                                                            <StatusTag
                                                              status={
                                                                pool.status
                                                              }
                                                            />
                                                          }
                                                        />
                                                        {episodes.length >
                                                          0 && (
                                                          <TreeChildren>
                                                            {episodes.map(
                                                              (ep) => (
                                                                <TreeNode
                                                                  key={ep.id}
                                                                  level={5}
                                                                  icon={
                                                                    ICONS.episode
                                                                  }
                                                                  label={
                                                                    ep.id.slice(
                                                                      0,
                                                                      12,
                                                                    ) + "..."
                                                                  }
                                                                  count={null}
                                                                  onClick={() =>
                                                                    onNavigate(
                                                                      "episode-requests",
                                                                      null,
                                                                    )
                                                                  }
                                                                  extra={
                                                                    <StatusTag
                                                                      status={
                                                                        ep.status
                                                                      }
                                                                    />
                                                                  }
                                                                />
                                                              ),
                                                            )}
                                                          </TreeChildren>
                                                        )}
                                                      </div>
                                                    );
                                                  })}
                                                </TreeChildren>
                                              )}
                                            </div>
                                          );
                                        })}
                                      </TreeChildren>
                                    )}
                                  </div>
                                );
                              })}
                            </TreeChildren>
                          )}
                        </div>
                      );
                    })}
                  </TreeChildren>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function TreeChildren({ children }: { children: React.ReactNode }) {
  return (
    <div className="mt-1 ml-6 space-y-1 border-l border-[rgba(255,255,255,0.06)] pl-4">
      {children}
    </div>
  );
}

function TreeNode({
  level,
  icon,
  label,
  count,
  onClick,
  extra,
}: {
  level: number;
  icon: string;
  label: string;
  count: string | null;
  onClick: () => void;
  extra?: React.ReactNode;
}) {
  const color = LEVEL_COLORS[level % LEVEL_COLORS.length];
  const sizes = [
    "px-3 py-2.5 text-[14px] font-semibold",
    "px-3 py-2 text-[13px] font-medium",
    "px-3 py-1.5 text-[12px] font-medium",
    "px-3 py-1.5 text-[12px]",
    "px-3 py-1 text-[11px]",
    "px-3 py-1 text-[11px]",
  ];
  const opacity = Math.max(0.15, 0.4 - level * 0.05);

  return (
    <button
      className={`flex w-full items-center gap-2 rounded-lg text-left transition-colors ${sizes[level] ?? sizes[5]}`}
      style={{
        border: `1px solid ${color.border}${Math.round(opacity * 255)
          .toString(16)
          .padStart(2, "0")}`,
        background: color.bg,
      }}
      onClick={onClick}
    >
      <span style={{ color: color.text }}>{icon}</span>
      <span className="text-[var(--foreground)]">{label}</span>
      {extra}
      {count !== null && (
        <span className="ml-auto text-[11px] text-[var(--text-muted)]">
          {count}
        </span>
      )}
    </button>
  );
}
