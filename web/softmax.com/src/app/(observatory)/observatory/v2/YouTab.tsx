"use client";

import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";

import type {
  LeaderboardEntryPublic,
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { formatRelativeTime } from "@observatory/utils/datetime";

import { Btn, Chip, Eyebrow } from "./components/primitives";
import {
  InPlacementsCard,
  RankedCard,
  SubmitCard,
} from "./components/LeagueCards";
import { useLeagueLadders } from "./hooks/useLeagueLadders";
import type { MyOverview } from "./hooks/useMyOverview";
import { useMyOverview } from "./hooks/useMyOverview";
import type { Highlight } from "./hooks/useNewsFeed";
import { useNewsFeed } from "./hooks/useNewsFeed";
import { apiPost } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";

export function YouTab() {
  const { data: explorerData, refreshData } = useV2Explorer();
  const myState = useMyOverview();

  const players = myState.data?.players ?? [];
  const [selectedPlayerId, setSelectedPlayerId] = useState<string | null>(null);

  useEffect(() => {
    if (players.length === 0) {
      setSelectedPlayerId(null);
      return;
    }
    if (
      selectedPlayerId != null &&
      players.some((p) => p.id === selectedPlayerId)
    ) {
      return;
    }
    const preferred = players.find((p) => p.is_default) ?? players[0] ?? null;
    setSelectedPlayerId(preferred?.id ?? null);
  }, [players, selectedPlayerId]);

  const selectedPlayer = useMemo(
    () => players.find((p) => p.id === selectedPlayerId) ?? null,
    [players, selectedPlayerId],
  );

  const onSubmitted = () => {
    void refreshData();
    myState.refresh();
  };

  return (
    <OverviewBody
      my={myState.data}
      loading={myState.loading}
      error={myState.error}
      players={players}
      selectedPlayer={selectedPlayer}
      onSelectPlayer={setSelectedPlayerId}
      leagues={explorerData.leagues}
      onSubmitted={onSubmitted}
      onPlayerCreated={(p) => {
        setSelectedPlayerId(p.id);
        myState.refresh();
        void refreshData();
      }}
    />
  );
}

function PlayerSelector({
  players,
  selectedPlayer,
  onSelectPlayer,
  onPlayerCreated,
}: {
  players: PlayerResponse[];
  selectedPlayer: PlayerResponse | null;
  onSelectPlayer: (id: string) => void;
  onPlayerCreated: (p: PlayerResponse) => void;
}) {
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (event: MouseEvent) => {
      if (!rootRef.current) return;
      if (!rootRef.current.contains(event.target as Node)) {
        setOpen(false);
        setAdding(false);
        setError(null);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  const handleCreate = async () => {
    const trimmed = newName.trim();
    if (!trimmed) return;
    setSaving(true);
    setError(null);
    try {
      const created = await apiPost<PlayerResponse>("/players", {
        name: trimmed,
      });
      onPlayerCreated(created);
      setNewName("");
      setAdding(false);
      setOpen(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-2 rounded-[4px] border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-[13px] text-[var(--ink)] hover:bg-[var(--surface-alt)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
      >
        <span className="eyebrow text-[10px] text-[var(--fg-muted)]">
          Player
        </span>
        <span className="font-semibold">
          {selectedPlayer ? selectedPlayer.name : "Select player"}
        </span>
        <span className="text-[var(--fg-subtle)]">▾</span>
      </button>
      {open ? (
        <div className="absolute top-[calc(100%+6px)] right-0 z-30 min-w-[220px] overflow-hidden rounded-[4px] border border-[var(--border)] bg-[var(--surface)] shadow-lg">
          {players.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => {
                onSelectPlayer(p.id);
                setOpen(false);
              }}
              className={clsx(
                "flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-[13px] hover:bg-[var(--surface-alt)]",
                selectedPlayer?.id === p.id &&
                  "bg-[var(--accent-soft)] text-[var(--ink)]",
              )}
            >
              <span className="font-semibold">{p.name}</span>
              {p.is_default ? <Chip tone="info">Default</Chip> : null}
            </button>
          ))}
          <div className="border-t border-[var(--border)]">
            {adding ? (
              <div className="flex flex-col gap-2 p-3">
                <input
                  autoFocus
                  value={newName}
                  disabled={saving}
                  placeholder="Player name"
                  onChange={(e) => setNewName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void handleCreate();
                    if (e.key === "Escape") {
                      setAdding(false);
                      setNewName("");
                      setError(null);
                    }
                  }}
                  className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-[13px] focus:border-[var(--accent-strong)] focus:outline-none"
                />
                {error ? (
                  <span className="text-[11px] text-[var(--err)]">{error}</span>
                ) : null}
                <div className="flex justify-end gap-2">
                  <Btn
                    tone="ghost"
                    size="sm"
                    onClick={() => {
                      setAdding(false);
                      setNewName("");
                      setError(null);
                    }}
                    disabled={saving}
                  >
                    Cancel
                  </Btn>
                  <Btn
                    tone="primary"
                    size="sm"
                    onClick={() => void handleCreate()}
                    disabled={saving || !newName.trim()}
                  >
                    {saving ? "Saving…" : "Add"}
                  </Btn>
                </div>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAdding(true)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)]"
              >
                + Add Player
              </button>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function OverviewBody({
  my,
  loading,
  error,
  players,
  selectedPlayer,
  onSelectPlayer,
  leagues,
  onSubmitted,
  onPlayerCreated,
}: {
  my: MyOverview | null;
  loading: boolean;
  error: Error | null;
  players: PlayerResponse[];
  selectedPlayer: PlayerResponse | null;
  onSelectPlayer: (id: string) => void;
  leagues: LeaguePublic[];
  onSubmitted: () => void;
  onPlayerCreated: (p: PlayerResponse) => void;
}) {
  if (loading) {
    return (
      <div className="px-6 py-5 text-sm text-[var(--text-muted)] italic">
        Loading…
      </div>
    );
  }
  if (error) {
    return (
      <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
        {error.message}
      </div>
    );
  }
  if (!my) {
    return (
      <div className="px-6 py-5 text-sm text-[var(--text-muted)] italic">
        No data.
      </div>
    );
  }

  if (my.players.length === 0) {
    return <NoPlayerPrompt onCreated={onPlayerCreated} />;
  }

  if (!selectedPlayer) {
    return (
      <div className="px-6 py-5 text-sm text-[var(--text-muted)] italic">
        Select a player from the top-right dropdown.
      </div>
    );
  }

  return (
    <div className="grid min-h-full grid-cols-1 gap-0 md:grid-cols-[1fr_280px]">
      <div className="min-h-full bg-[var(--bg)] md:border-r md:border-[var(--border)]">
        <NewsFeed currentPlayerId={selectedPlayer.id} />
      </div>
      <div className="min-h-full space-y-4 bg-[var(--surface)] px-4 pt-4 md:pt-5">
        {players.length > 1 && (
          <PlayerSelector
            players={players}
            selectedPlayer={selectedPlayer}
            onSelectPlayer={onSelectPlayer}
            onPlayerCreated={onPlayerCreated}
          />
        )}
        <LeagueCardsPanel
          player={selectedPlayer}
          leagues={leagues}
          memberships={my.memberships}
          submissions={my.submissions}
          policies={my.policyVersions}
          onSubmitted={onSubmitted}
        />
      </div>
    </div>
  );
}

function NoPlayerPrompt({
  onCreated,
}: {
  onCreated: (p: PlayerResponse) => void;
}) {
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async () => {
    const trimmed = name.trim();
    if (!trimmed) return;
    setSaving(true);
    setError(null);
    try {
      const created = await apiPost<PlayerResponse>("/players", {
        name: trimmed,
      });
      onCreated(created);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="flex flex-col items-center gap-4 px-6 py-8 text-center">
      <Eyebrow tone="accent">Welcome</Eyebrow>
      <h2 className="text-[28px] text-[var(--ink)]">
        What should we call you?
      </h2>
      <p className="max-w-[420px] text-[13px] text-[var(--text-muted)] italic">
        Pick a player name. This is what shows up on cards, leaderboards, and
        league activity.
      </p>
      <div className="flex w-full max-w-[380px] items-center gap-2">
        <input
          autoFocus
          value={name}
          disabled={saving}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void handleCreate();
          }}
          placeholder="e.g. dinky"
          className="flex-1 rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[14px] focus:border-[var(--accent-strong)] focus:outline-none"
        />
        <Btn
          tone="primary"
          size="md"
          onClick={() => void handleCreate()}
          disabled={saving || !name.trim()}
        >
          {saving ? "Saving…" : "Create player"}
        </Btn>
      </div>
      {error ? (
        <span className="text-[12px] text-[var(--err)]">{error}</span>
      ) : null}
    </section>
  );
}

type LeagueCardEntry = {
  league: LeaguePublic;
  variant: "ranked" | "placing" | "not_entered";
  membership: LeaguePolicyMembershipPublic | null;
  submission: LeagueSubmissionPublic | null;
};

function LeagueCardsPanel({
  player,
  leagues,
  memberships,
  submissions,
  policies,
  onSubmitted,
}: {
  player: PlayerResponse;
  leagues: LeaguePublic[];
  memberships: LeaguePolicyMembershipPublic[];
  submissions: LeagueSubmissionPublic[];
  policies: V2PolicyVersionRow[];
  onSubmitted: () => void;
}) {
  const entries = useMemo<LeagueCardEntry[]>(() => {
    const byLeague = new Map<string, LeagueCardEntry>();
    for (const league of leagues) {
      byLeague.set(league.id, {
        league,
        variant: "not_entered",
        membership: null,
        submission: null,
      });
    }
    for (const m of memberships) {
      if (!m.is_active) continue;
      if (m.player?.id !== player.id) continue;
      const existing = byLeague.get(m.league.id) ?? {
        league: m.league,
        variant: "not_entered" as const,
        membership: null,
        submission: null,
      };
      byLeague.set(m.league.id, {
        ...existing,
        league: m.league,
        variant: "ranked",
        membership: m,
      });
    }
    for (const s of submissions) {
      if (s.player?.id !== player.id) continue;
      if (s.status !== "pending" && s.status !== "processing") continue;
      const existing = byLeague.get(s.league.id);
      if (existing && existing.variant === "ranked") continue;
      byLeague.set(s.league.id, {
        league: s.league,
        variant: "placing",
        membership: null,
        submission: s,
      });
    }
    return Array.from(byLeague.values()).sort((a, b) => {
      const order = { ranked: 0, placing: 1, not_entered: 2 } as const;
      const diff = order[a.variant] - order[b.variant];
      if (diff !== 0) return diff;
      return a.league.name.localeCompare(b.league.name);
    });
  }, [player.id, leagues, memberships, submissions]);

  const leagueIds = useMemo(() => entries.map((e) => e.league.id), [entries]);
  const laddersState = useLeagueLadders(leagueIds);

  return (
    <section>
      <div className="mb-3 border-b border-[var(--border-strong)] pb-1.5">
        <h3 className="eyebrow text-[var(--ink)]">Your Standings</h3>
      </div>
      {entries.length === 0 ? (
        <div className="rounded-[4px] border border-dashed border-[var(--border)] px-4 py-6 text-center text-[12px] text-[var(--text-muted)] italic">
          No leagues yet.
        </div>
      ) : laddersState.loading ? (
        <div className="flex flex-col gap-2">
          {entries.map((entry) => (
            <div
              key={entry.league.id}
              className="standing-card animate-pulse px-3 py-4"
            >
              <div className="h-3 w-2/3 rounded bg-[var(--surface-alt)]" />
              <div className="mt-2 h-4 w-1/2 rounded bg-[var(--surface-alt)]" />
              <div className="mt-2 h-3 w-1/3 rounded bg-[var(--surface-alt)]" />
            </div>
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          {entries.map((entry) => {
            const ladder = laddersState.data?.[entry.league.id];
            if (entry.variant === "ranked" && entry.membership) {
              return (
                <RankedCard
                  key={entry.league.id}
                  league={entry.league}
                  player={player}
                  membership={entry.membership}
                  ladder={ladder}
                />
              );
            }
            if (entry.variant === "placing" && entry.submission) {
              return (
                <InPlacementsCard
                  key={entry.league.id}
                  league={entry.league}
                  player={player}
                  submission={entry.submission}
                  ladder={ladder}
                />
              );
            }
            return (
              <SubmitCard
                key={entry.league.id}
                league={entry.league}
                player={player}
                policies={policies}
                ladder={ladder}
                onSubmitted={onSubmitted}
              />
            );
          })}
        </div>
      )}
    </section>
  );
}

function IconCrown() {
  return (
    <svg
      width={14}
      height={14}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M2 12l1.5-7L6 8l2-5 2 5 2.5-3L14 12z" />
      <path d="M2 12h12" />
    </svg>
  );
}

function IconTrend() {
  return (
    <svg
      width={14}
      height={14}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M2 12l4-4 3 2 5-6" />
      <path d="M10 4h4v4" />
    </svg>
  );
}

function IconBolt() {
  return (
    <svg
      width={14}
      height={14}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M9 1L3 9h5l-1 6 6-8H8z" />
    </svg>
  );
}

function IconFlag() {
  return (
    <svg
      width={14}
      height={14}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M3 2v12" />
      <path d="M3 2h8l-2 3 2 3H3" />
    </svg>
  );
}

function IconGraduate() {
  return (
    <svg
      width={14}
      height={14}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M8 1l6 3-6 3-6-3z" />
      <path d="M14 4v5" />
      <path d="M4 5.5v4c0 1.5 1.8 2.5 4 2.5s4-1 4-2.5v-4" />
    </svg>
  );
}

const KIND_META: Record<
  Highlight["kind"],
  { icon: typeof IconCrown; verb: string; tone: string }
> = {
  round_completed: {
    icon: IconFlag,
    verb: "round completed",
    tone: "var(--accent-strong)",
  },
  crowned: { icon: IconCrown, verb: "claimed #1", tone: "var(--ink-gold)" },
  climber: { icon: IconTrend, verb: "peaked higher", tone: "var(--ink-sage)" },
  surge: { icon: IconBolt, verb: "surging up", tone: "var(--ink-terracotta)" },
  graduated: { icon: IconGraduate, verb: "promoted", tone: "var(--ink-sage)" },
};

function MiniLeaderboard({
  entries,
  highlightPvId,
}: {
  entries: LeaderboardEntryPublic[];
  highlightPvId?: string;
}) {
  const { setDetailView } = useV2Explorer();
  if (entries.length === 0) return null;
  const top = entries.slice(0, 5);
  return (
    <div className="mt-3 overflow-hidden rounded-[3px] border border-[var(--border)]">
      <table className="w-full text-[11px]">
        <thead>
          <tr className="bg-[var(--surface-alt)] text-left text-[10px] font-semibold tracking-wide text-[var(--fg-muted)] uppercase">
            <th className="w-8 px-2.5 py-1.5">#</th>
            <th className="px-2.5 py-1.5">Policy</th>
            <th className="px-2.5 py-1.5 text-right">Avg Score</th>
            <th className="px-2.5 py-1.5 text-right">Rounds</th>
          </tr>
        </thead>
        <tbody>
          {top.map((e, i) => {
            const isHighlighted = e.policy_version_id === highlightPvId;
            return (
              <tr
                key={e.policy_version_id}
                className={clsx(
                  "border-t border-[var(--border)]",
                  isHighlighted && "bg-[var(--accent-soft)]",
                )}
              >
                <td className="px-2.5 py-1.5 font-mono text-[var(--fg-muted)]">
                  {i + 1}
                </td>
                <td className="px-2.5 py-1.5">
                  {e.player_id ? (
                    <button
                      type="button"
                      onClick={() =>
                        setDetailView({ type: "player", id: e.player_id! })
                      }
                      className="cursor-pointer font-semibold text-[var(--ink)] hover:underline"
                    >
                      {e.player_name ?? e.policy_label}
                    </button>
                  ) : (
                    <span className="text-[var(--fg)]">{e.policy_label}</span>
                  )}
                </td>
                <td className="px-2.5 py-1.5 text-right font-mono font-semibold">
                  {e.avg_score.toFixed(1)}
                </td>
                <td className="px-2.5 py-1.5 text-right font-mono text-[var(--fg-muted)]">
                  {e.rounds_played}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {entries.length > 5 && (
        <div className="border-t border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1 text-[10px] text-[var(--fg-subtle)]">
          +{entries.length - 5} more{" "}
          {entries.length - 5 === 1 ? "policy" : "policies"}
        </div>
      )}
    </div>
  );
}

function ScoreBar({
  score,
  fieldScores,
}: {
  score: number;
  fieldScores: number[];
}) {
  if (fieldScores.length < 2) return null;
  const min = Math.min(...fieldScores);
  const max = Math.max(...fieldScores);
  const range = max - min || 1;
  const pct = Math.max(0, Math.min(100, ((score - min) / range) * 100));
  const median = [...fieldScores].sort((a, b) => a - b)[
    Math.floor(fieldScores.length / 2)
  ];
  const medianPct = ((median - min) / range) * 100;

  return (
    <div className="mt-3">
      <div className="mb-1 flex items-baseline justify-between text-[10px] text-[var(--fg-muted)]">
        <span className="font-mono">{min.toFixed(1)}</span>
        <span className="font-mono font-semibold text-[var(--ink)]">
          {score.toFixed(1)}
        </span>
        <span className="font-mono">{max.toFixed(1)}</span>
      </div>
      <div className="relative h-2 w-full rounded-full bg-[var(--surface-alt)]">
        <div
          className="absolute top-0 left-0 h-full rounded-full bg-[var(--accent-strong)]"
          style={{ width: `${pct}%` }}
        />
        <div
          className="absolute top-0 h-full w-px bg-[var(--fg-subtle)]"
          style={{ left: `${medianPct}%` }}
          title={`Field median: ${median.toFixed(1)}`}
        />
      </div>
      <div className="mt-0.5 text-[9px] text-[var(--fg-subtle)]">
        Field distribution · median {median.toFixed(1)}
      </div>
    </div>
  );
}

function RankBadge({ rank, total }: { rank: number; total: number }) {
  const color =
    rank === 1
      ? "text-[var(--ink-gold)]"
      : rank === 2
        ? "text-[var(--fg-muted)]"
        : rank === 3
          ? "text-[var(--ink-terracotta)]"
          : "text-[var(--fg-subtle)]";
  return (
    <span className="font-mono text-[11px]">
      <span className={clsx("font-semibold", color)}>#{rank}</span>
      <span className="text-[var(--fg-muted)]"> of {total}</span>
    </span>
  );
}

function FeedPost({
  h,
  isMine,
  leaderboard,
}: {
  h: Highlight;
  isMine: boolean;
  leaderboard: LeaderboardEntryPublic[];
}) {
  const meta = KIND_META[h.kind];
  const Icon = meta.icon;
  const { setActiveTab, setDetailView } = useV2Explorer();
  const policyName = h.policyLabel.replace(/:v\d+$/, "");

  const goDivision = () => {
    setActiveTab("divisions");
    setDetailView({ type: "division", id: h.divisionId });
  };

  const goPost = () => goDivision();

  const onCardClick = (e: React.MouseEvent) => {
    const target = e.target as HTMLElement;
    if (target.closest("button, a, input, textarea")) return;
    goPost();
  };

  const fieldScores = leaderboard.map((e) => e.avg_score);

  if (h.kind === "round_completed") {
    return (
      <article
        onClick={onCardClick}
        className="cursor-pointer rounded-[4px] border border-[var(--border)] bg-[var(--surface)] px-4 py-3.5 transition-colors hover:border-[var(--border-strong)]"
      >
        <div className="flex items-center gap-2">
          <span style={{ color: meta.tone }}>
            <Icon />
          </span>
          <button
            type="button"
            onClick={goDivision}
            className="prose-serif text-[13px] font-semibold text-[var(--ink)] hover:underline"
          >
            {h.divisionName} Division
          </button>
          <span className="text-[12px] text-[var(--fg-muted)]">
            Round #{h.rank} completed
          </span>
          <span className="ml-auto text-[11px] text-[var(--fg-subtle)]">
            {formatRelativeTime(h.date)}
          </span>
        </div>
        <p className="prose-serif mt-1.5 text-[13px] leading-relaxed text-[var(--fg)]">
          Round #{h.rank} has finished in {h.divisionName} with{" "}
          {h.totalPolicies} {h.totalPolicies === 1 ? "policy" : "policies"}{" "}
          competing.
          {h.delta > 1
            ? ` ${h.delta} rounds completed so far this season.`
            : ""}
        </p>
        <MiniLeaderboard entries={leaderboard} />
      </article>
    );
  }

  let body: string;
  switch (h.kind) {
    case "crowned":
      body = `${policyName} has taken the #1 spot in ${h.divisionName} across a field of ${h.totalPolicies}.`;
      break;
    case "climber":
      body = `${policyName} peaked ${h.delta} places above its current rank of #${h.rank} in ${h.divisionName}.`;
      break;
    case "surge":
      body = `${policyName} entered ${h.divisionName} and surged to #${h.rank} of ${h.totalPolicies} within its first ${h.rank === 1 ? "round" : "few rounds"}.`;
      break;
    case "graduated":
      body = `${policyName} has been promoted in ${h.divisionName}.`;
      break;
  }

  return (
    <article
      onClick={onCardClick}
      className={clsx(
        "cursor-pointer rounded-[4px] border border-[var(--border)] bg-[var(--surface)] px-4 py-3.5 transition-colors hover:border-[var(--border-strong)]",
        isMine && "border-l-2 border-l-[var(--accent-strong)]",
      )}
    >
      <div className="flex items-center gap-2">
        <span style={{ color: meta.tone }}>
          <Icon />
        </span>
        {h.playerId ? (
          <button
            type="button"
            onClick={() => setDetailView({ type: "player", id: h.playerId! })}
            className="prose-serif text-[13px] font-semibold text-[var(--ink)] hover:underline"
          >
            {h.playerName}
          </button>
        ) : (
          <span className="prose-serif text-[13px] font-semibold text-[var(--ink)]">
            {h.playerName}
          </span>
        )}
        <span className="text-[12px] text-[var(--fg-muted)]">{meta.verb}</span>
        {isMine && (
          <span className="eyebrow text-[9px] text-[var(--accent-strong)]">
            You
          </span>
        )}
        <span className="ml-auto text-[11px] text-[var(--fg-subtle)]">
          {formatRelativeTime(h.date)}
        </span>
      </div>
      <p className="prose-serif mt-1.5 text-[13px] leading-relaxed text-[var(--fg)]">
        {body}
      </p>

      <div className="mt-2 flex items-center gap-4">
        {h.rank > 0 && h.totalPolicies > 0 && (
          <RankBadge rank={h.rank} total={h.totalPolicies} />
        )}
        {h.avgScore != null && (
          <span className="font-mono text-[11px]">
            avg{" "}
            <span className="font-semibold text-[var(--ink)]">
              {h.avgScore.toFixed(1)}
            </span>
          </span>
        )}
        {h.roundsPlayed != null && (
          <span className="font-mono text-[11px] text-[var(--fg-muted)]">
            {h.roundsPlayed} {h.roundsPlayed === 1 ? "round" : "rounds"}
          </span>
        )}
        <button
          type="button"
          onClick={goDivision}
          className="text-[11px] text-[var(--accent-strong)] hover:underline"
        >
          {h.divisionName} →
        </button>
      </div>

      {h.avgScore != null && fieldScores.length >= 2 && (
        <ScoreBar score={h.avgScore} fieldScores={fieldScores} />
      )}
    </article>
  );
}

type FeedSort = "recent" | "engagement";
type FeedScope = "all" | "friends" | "mine";

function FeedDropdown({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const selected = options.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={clsx(
          "flex items-center gap-2 rounded-[3px] border px-3 py-1.5 text-[12px] font-[var(--font-sans)] font-semibold transition-colors",
          open
            ? "border-[var(--accent-strong)] bg-[var(--surface)] text-[var(--fg)]"
            : "border-[var(--border)] bg-[var(--surface)] text-[var(--fg)] hover:border-[var(--border-strong)]",
        )}
      >
        <span>{selected?.label}</span>
        <svg
          width={8}
          height={5}
          viewBox="0 0 8 5"
          className="text-[var(--fg-subtle)]"
        >
          <path d="M0 0l4 5 4-5z" fill="currentColor" />
        </svg>
      </button>
      {open && (
        <div className="absolute left-0 z-30 mt-1 min-w-[160px] overflow-hidden rounded-[4px] border border-[var(--border)] bg-[var(--surface)] shadow-lg">
          {options.map((o) => (
            <button
              key={o.value}
              type="button"
              onClick={() => {
                onChange(o.value);
                setOpen(false);
              }}
              className={clsx(
                "flex w-full items-center gap-2 px-3 py-2 text-left text-[12px] font-[var(--font-sans)] transition-colors hover:bg-[var(--surface-alt)]",
                o.value === value
                  ? "font-semibold text-[var(--fg)]"
                  : "text-[var(--fg-muted)]",
              )}
            >
              <span className="w-3 text-[10px] text-[var(--accent-strong)]">
                {o.value === value ? "✓" : ""}
              </span>
              <span>{o.label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function NewsFeed({ currentPlayerId }: { currentPlayerId: string }) {
  const { data } = useV2Explorer();
  const { highlights, leaderboards, loading } = useNewsFeed(data);

  const activeLeagueCount = data.leagues.length;

  const [scope, setScope] = useState<FeedScope>("all");
  const [sort, setSort] = useState<FeedSort>("recent");

  const filtered = useMemo(() => {
    let items = highlights;
    if (scope === "mine")
      items = items.filter((h) => h.playerId === currentPlayerId);
    // TODO: "Friends" currently just filters for any highlight with a playerId,
    // which is nearly all of them. Replace with a real friend/follow graph once
    // the backend supports it.
    if (scope === "friends") items = items.filter((h) => h.playerId != null);
    if (sort === "engagement") {
      items = [...items].sort(
        (a, b) => (b.commentCount ?? 0) - (a.commentCount ?? 0),
      );
    }
    return items;
  }, [highlights, scope, sort, currentPlayerId]);

  return (
    <section className="px-5 py-4 md:px-6 md:py-5">
      <div className="mb-0">
        <div className="mb-6 border-b border-[var(--border)] pb-4">
          <h1 className="text-[32px] leading-tight text-[var(--ink)]">
            News Feed
          </h1>
          <p className="prose-serif mt-1 text-[13px] leading-relaxed text-[var(--fg-muted)] italic">
            Highlights from {activeLeagueCount} active{" "}
            {activeLeagueCount === 1 ? "league" : "leagues"} — crownings,
            surges, promotions, and round results as they happen. Follow other
            players to see when their policies make waves.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <FeedDropdown
            value={scope}
            onChange={(v) => setScope(v as FeedScope)}
            options={[
              { value: "all", label: "Global" },
              { value: "friends", label: "Friends" },
              { value: "mine", label: "Me" },
            ]}
          />
          <span className="ml-auto" />
          <FeedDropdown
            value={sort}
            onChange={(v) => setSort(v as FeedSort)}
            options={[
              { value: "recent", label: "Most Recent" },
              { value: "engagement", label: "Most Engagement" },
            ]}
          />
        </div>
      </div>
      {loading ? (
        <div className="pt-4 text-[13px] text-[var(--text-muted)] italic">
          Loading…
        </div>
      ) : filtered.length === 0 ? (
        <div className="border-y border-dashed border-[var(--border)] py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          {highlights.length === 0
            ? "No league highlights yet. News will appear after rounds complete."
            : "No highlights match your filters."}
        </div>
      ) : (
        <div className="flex flex-col gap-3 pt-2">
          {filtered.map((h) => (
            <FeedPost
              key={h.id}
              h={h}
              isMine={h.playerId === currentPlayerId}
              leaderboard={leaderboards[h.divisionId] ?? []}
            />
          ))}
        </div>
      )}
    </section>
  );
}
