"use client";

import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";

import type {
  CompetitionEventPublic,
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
import { apiPost } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";

const ACTIVITY_LIMIT = 20;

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
      publicEvents={explorerData.events}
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
  publicEvents,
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
  publicEvents: CompetitionEventPublic[];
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

  const activityEvents = buildActivityEvents(
    my,
    selectedPlayer.id,
    publicEvents,
  );

  return (
    <div className="grid min-h-full grid-cols-1 gap-0 md:grid-cols-[1fr_280px]">
      <div className="min-h-full bg-[var(--bg)] md:border-r md:border-[var(--border)]">
        <NewsFeed currentPlayerId={selectedPlayer.id} events={activityEvents} />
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

function buildActivityEvents(
  my: MyOverview,
  selectedPlayerId: string,
  publicEvents: CompetitionEventPublic[],
): CompetitionEventPublic[] {
  const activeMemberships = my.memberships.filter(
    (membership) =>
      membership.is_active && membership.player?.id === selectedPlayerId,
  );
  const activeDivisionIds = new Set(
    activeMemberships.map((membership) => membership.division.id),
  );
  const relevantLeagueIds = new Set(
    activeMemberships.map((membership) => membership.league.id),
  );
  for (const submission of my.submissions) {
    if (submission.player?.id !== selectedPlayerId) continue;
    if (submission.status !== "pending" && submission.status !== "processing") {
      continue;
    }
    relevantLeagueIds.add(submission.league.id);
  }

  const eventsById = new Map<string, CompetitionEventPublic>();
  for (const event of my.events) {
    if (event.player?.id === selectedPlayerId) {
      eventsById.set(event.id, event);
    }
  }
  for (const event of publicEvents) {
    const divisionId = event.division?.id;
    const leagueId = event.league?.id;
    if (
      (divisionId != null && activeDivisionIds.has(divisionId)) ||
      (leagueId != null && relevantLeagueIds.has(leagueId))
    ) {
      eventsById.set(event.id, event);
    }
  }

  return Array.from(eventsById.values())
    .sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    )
    .slice(0, ACTIVITY_LIMIT);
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

function IconPlace() {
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

function IconAlert() {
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
      <path d="M8 2l6 11H2z" />
      <path d="M8 6v3.5" />
      <path d="M8 12h.01" />
    </svg>
  );
}

const EVENT_META: Record<
  CompetitionEventPublic["event_type"],
  { icon: typeof IconFlag; label: string; tone: string }
> = {
  round_completed: {
    icon: IconFlag,
    label: "Round result",
    tone: "var(--accent-strong)",
  },
  league_policy_membership_placed: {
    icon: IconPlace,
    label: "Placement",
    tone: "var(--ink-sage)",
  },
  policy_error: {
    icon: IconAlert,
    label: "Policy issue",
    tone: "var(--err)",
  },
};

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

function FeedPost({
  event,
  isMine,
}: {
  event: CompetitionEventPublic;
  isMine: boolean;
}) {
  const meta = EVENT_META[event.event_type];
  const Icon = meta.icon;
  const { setActiveTab, setDetailView } = useV2Explorer();
  const rankingShifts = roundCompletedPayload(event)?.ranking_shifts ?? [];
  const visibleShifts = rankingShifts.slice(0, 4);

  const openPlayer = () => {
    if (!event.player) return;
    setDetailView({ type: "player", id: event.player.id });
  };
  const openDivision = () => {
    if (!event.division) return;
    setActiveTab("leagues");
    setDetailView({ type: "division", id: event.division.id });
  };
  const openLeague = () => {
    if (!event.league) return;
    setActiveTab("leagues");
    setDetailView({ type: "league", id: event.league.id });
  };

  const action =
    event.round_id != null
      ? {
          label: "View round →",
          onClick: () => {
            setActiveTab("rounds");
            setDetailView({ type: "round", id: event.round_id! });
          },
        }
      : event.division != null
        ? {
            label: "View division →",
            onClick: openDivision,
          }
        : event.league != null
          ? {
              label: "View league →",
              onClick: openLeague,
            }
          : null;

  return (
    <article
      className={clsx(
        "rounded-[4px] border border-[var(--border)] bg-[var(--surface)] px-4 py-3.5",
        isMine && "border-l-2 border-l-[var(--accent-strong)]",
      )}
    >
      <div className="flex items-center gap-2">
        <span style={{ color: meta.tone }}>
          <Icon />
        </span>
        {event.player ? (
          <button
            type="button"
            onClick={openPlayer}
            className="prose-serif text-[13px] font-semibold text-[var(--ink)] hover:underline"
          >
            {event.player.name}
          </button>
        ) : event.division ? (
          <button
            type="button"
            onClick={openDivision}
            className="prose-serif text-[13px] font-semibold text-[var(--ink)] hover:underline"
          >
            {event.division.name}
          </button>
        ) : event.league ? (
          <button
            type="button"
            onClick={openLeague}
            className="prose-serif text-[13px] font-semibold text-[var(--ink)] hover:underline"
          >
            {event.league.name}
          </button>
        ) : (
          <span className="prose-serif text-[13px] font-semibold text-[var(--ink)]">
            Competition
          </span>
        )}
        <span className="text-[12px] text-[var(--fg-muted)]">{meta.label}</span>
        {isMine ? (
          <span className="eyebrow text-[9px] text-[var(--accent-strong)]">
            You
          </span>
        ) : null}
        <span className="ml-auto text-[11px] text-[var(--fg-subtle)]">
          {formatRelativeTime(event.created_at)}
        </span>
      </div>
      <div className="mt-1.5">
        <div className="prose-serif text-[13px] font-semibold text-[var(--ink)]">
          {event.headline}
        </div>
        <p className="prose-serif mt-1 text-[13px] leading-relaxed text-[var(--fg)]">
          {event.summary}
        </p>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {event.league ? <Chip tone="info">{event.league.name}</Chip> : null}
        {event.policy_version ? (
          <span className="font-mono text-[11px] text-[var(--fg-muted)]">
            {event.policy_version.label}
          </span>
        ) : null}
        {action ? (
          <button
            type="button"
            onClick={action.onClick}
            className="text-[11px] text-[var(--accent-strong)] hover:underline"
          >
            {action.label}
          </button>
        ) : null}
      </div>
      {visibleShifts.length > 0 ? (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {visibleShifts.map((shift) => (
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
          {rankingShifts.length > visibleShifts.length ? (
            <span className="px-1 py-1 text-[11px] text-[var(--fg-subtle)]">
              +{rankingShifts.length - visibleShifts.length}
            </span>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}

function NewsFeed({
  currentPlayerId,
  events,
}: {
  currentPlayerId: string;
  events: CompetitionEventPublic[];
}) {
  const activeLeagueCount = new Set(
    events.flatMap((event) => (event.league?.id ? [event.league.id] : [])),
  ).size;

  return (
    <section className="px-5 py-4 md:px-6 md:py-5">
      <div className="mb-6 border-b border-[var(--border)] pb-4">
        <div className="flex items-baseline justify-between gap-3">
          <h1 className="text-[32px] leading-tight text-[var(--ink)]">
            News Feed
          </h1>
          <span className="text-[11px] text-[var(--fg-subtle)]">
            {events.length} recent
          </span>
        </div>
        <p className="prose-serif mt-1 text-[13px] leading-relaxed text-[var(--fg-muted)] italic">
          Real competition events for this player — placements, round
          completions, and policy issues across {activeLeagueCount}{" "}
          {activeLeagueCount === 1 ? "league" : "leagues"}.
        </p>
      </div>
      {events.length === 0 ? (
        <div className="border-y border-dashed border-[var(--border)] py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No competition events yet. News appears after placements or completed
          rounds.
        </div>
      ) : (
        <div className="flex flex-col gap-3 pt-2">
          {events.map((event) => (
            <FeedPost
              key={event.id}
              event={event}
              isMine={event.player?.id === currentPlayerId}
            />
          ))}
        </div>
      )}
    </section>
  );
}
