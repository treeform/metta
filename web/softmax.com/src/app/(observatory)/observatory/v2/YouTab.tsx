"use client";

import clsx from "clsx";
import { useMemo, useState } from "react";

import type {
  CompetitionEventPublic,
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";
import { policyVersionRoute } from "@observatory/lib/routes";

import { formatRelativeTime } from "@observatory/utils/datetime";

import { Btn, Chip, Eyebrow } from "./components/primitives";
import {
  InPlacementsCard,
  RankedCard,
  SubmitCard,
} from "./components/LeagueCards";
import { useLeagueLadders } from "./hooks/useLeagueLadders";
import type { MyOverview } from "./hooks/useMyOverview";
import { apiPost } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";

const ACTIVITY_LIMIT = 20;
const POLICY_PAGE_SIZE = 12;

export function YouTab() {
  const {
    data: explorerData,
    refreshData,
    myOverview: myState,
    selectedPlayer,
    setSelectedPlayerId,
  } = useV2Explorer();
  const onSubmitted = () => {
    void refreshData();
    myState.refresh();
  };

  return (
    <OverviewBody
      my={myState.data}
      loading={myState.loading}
      error={myState.error}
      selectedPlayer={selectedPlayer}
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

function OverviewBody({
  my,
  loading,
  error,
  selectedPlayer,
  leagues,
  publicEvents,
  onSubmitted,
  onPlayerCreated,
}: {
  my: MyOverview | null;
  loading: boolean;
  error: Error | null;
  selectedPlayer: PlayerResponse | null;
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
    <div
      data-testid="you-overview-layout"
      className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_420px] xl:grid-cols-[minmax(0,1fr)_460px]"
    >
      <div data-testid="you-activity-column" className="min-w-0">
        <RecentActivity player={selectedPlayer} events={activityEvents} />
      </div>
      <aside
        data-testid="you-standings-rail"
        className="min-w-0 space-y-6 lg:col-start-2"
      >
        <LeagueCardsPanel
          player={selectedPlayer}
          leagues={leagues}
          memberships={my.memberships}
          submissions={my.submissions}
          policies={my.policyVersions}
          onSubmitted={onSubmitted}
        />
        <YourPlayersPanel
          players={my.players}
          selectedPlayer={selectedPlayer}
          policies={my.policyVersions}
        />
        <YourPoliciesPanel
          player={selectedPlayer}
          policies={my.policyVersions}
        />
      </aside>
    </div>
  );
}

function playerDetailHref(playerId: string): string {
  return `/observatory/v2#tab=you&detail=player:${encodeURIComponent(playerId)}`;
}

function YourPlayersPanel({
  players,
  selectedPlayer,
  policies,
}: {
  players: PlayerResponse[];
  selectedPlayer: PlayerResponse;
  policies: V2PolicyVersionRow[];
}) {
  const { setDetailView } = useV2Explorer();
  const policyCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const policy of policies) {
      if (policy.player_id == null) continue;
      counts.set(policy.player_id, (counts.get(policy.player_id) ?? 0) + 1);
    }
    return counts;
  }, [policies]);

  return (
    <section data-testid="your-players-panel">
      <div className="mb-3 flex items-end justify-between gap-3 border-b border-[var(--border-strong)] pb-1.5">
        <div>
          <h3 className="eyebrow text-[var(--ink)]">Your players</h3>
          <div className="mt-1 text-[11px] text-[var(--fg-muted)]">
            {players.length} {players.length === 1 ? "player" : "players"}
          </div>
        </div>
      </div>
      <div className="divide-y divide-[var(--border)] border-y border-[var(--border)]">
        {players.map((player) => {
          const selected = player.id === selectedPlayer.id;
          const policyCount = policyCounts.get(player.id) ?? 0;
          return (
            <a
              key={player.id}
              href={playerDetailHref(player.id)}
              onClick={(event) => {
                if (
                  event.defaultPrevented ||
                  event.button !== 0 ||
                  event.metaKey ||
                  event.altKey ||
                  event.ctrlKey ||
                  event.shiftKey
                ) {
                  return;
                }
                event.preventDefault();
                setDetailView({ type: "player", id: player.id });
              }}
              className={clsx(
                "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 border-l-2 border-l-transparent px-3 py-2.5 text-[12px] text-[var(--ink)] no-underline transition-colors hover:bg-[var(--surface-alt)] hover:no-underline",
                selected &&
                  "border-l-[var(--accent-strong)] bg-[var(--surface-alt)]",
              )}
            >
              <span className="min-w-0">
                <span className="flex min-w-0 items-center gap-2">
                  <span className="truncate font-semibold text-[var(--ink)]">
                    {player.name}
                  </span>
                  {player.is_default ? <Chip tone="info">Default</Chip> : null}
                </span>
              </span>
              <span className="shrink-0 text-[11px] text-[var(--fg-muted)]">
                {policyCount} {policyCount === 1 ? "policy" : "policies"}
              </span>
            </a>
          );
        })}
      </div>
    </section>
  );
}

function YourPoliciesPanel({
  player,
  policies,
}: {
  player: PlayerResponse;
  policies: V2PolicyVersionRow[];
}) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const normalizedQuery = query.trim().toLowerCase();
  const scopedPolicies = useMemo(
    () =>
      policies.filter(
        (policy) => policy.player_id === player.id || policy.player_id == null,
      ),
    [player.id, policies],
  );
  const rows = useMemo(() => {
    return scopedPolicies
      .filter((policy) => {
        if (!normalizedQuery) return true;
        return [
          policy.policy_name,
          `v${policy.version}`,
          `${policy.policy_name}:v${policy.version}`,
          policy.policy_version_id,
          policy.player_name ?? "unbound",
        ].some((value) => value.toLowerCase().includes(normalizedQuery));
      })
      .slice()
      .sort(
        (a, b) =>
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
      );
  }, [normalizedQuery, scopedPolicies]);
  const totalPages = Math.max(1, Math.ceil(rows.length / POLICY_PAGE_SIZE));
  const currentPage = Math.min(page, totalPages - 1);
  const pageRows = rows.slice(
    currentPage * POLICY_PAGE_SIZE,
    (currentPage + 1) * POLICY_PAGE_SIZE,
  );

  return (
    <section data-testid="your-policies-panel">
      <div className="mb-3 flex items-end justify-between gap-3 border-b border-[var(--border-strong)] pb-1.5">
        <div>
          <h3 className="eyebrow text-[var(--ink)]">Your policies</h3>
          <div className="mt-1 text-[11px] text-[var(--fg-muted)]">
            {scopedPolicies.length}{" "}
            {scopedPolicies.length === 1 ? "policy" : "policies"}
          </div>
        </div>
      </div>
      <input
        value={query}
        aria-label="Search your policies"
        placeholder="Search policies"
        onChange={(event) => {
          setQuery(event.target.value);
          setPage(0);
        }}
        className="mb-2 w-full rounded-[3px] border border-[var(--border)] bg-[var(--bg)] px-2 py-1.5 text-[12px] text-[var(--ink)] focus:border-[var(--accent-strong)] focus:outline-none"
      />
      {pageRows.length === 0 ? (
        <div className="rounded-[4px] border border-dashed border-[var(--border)] px-4 py-5 text-center text-[12px] text-[var(--text-muted)] italic">
          {normalizedQuery
            ? "No matching policies."
            : `No policies for ${player.name}.`}
        </div>
      ) : (
        <div className="max-h-[420px] overflow-y-auto border-y border-[var(--border)]">
          <div className="hidden grid-cols-[minmax(0,1fr)_92px] gap-3 border-b border-[var(--border)] px-3 py-1.5 text-[10px] font-semibold text-[var(--fg-muted)] uppercase sm:grid">
            <span>Policy</span>
            <span className="text-right">Created</span>
          </div>
          <div className="divide-y divide-[var(--border)]">
            {pageRows.map((policy) => (
              <a
                key={policy.policy_version_id}
                href={policyVersionRoute(policy.policy_version_id)}
                className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 px-3 py-2.5 text-[12px] text-[var(--ink)] no-underline transition-colors hover:bg-[var(--surface-alt)] hover:no-underline sm:grid-cols-[minmax(0,1fr)_92px]"
              >
                <span className="min-w-0">
                  <span className="block truncate font-semibold text-[var(--ink)]">
                    {policy.policy_name}:v{policy.version}
                  </span>
                  <span className="mt-0.5 block truncate text-[10px] text-[var(--fg-subtle)] sm:hidden">
                    {formatRelativeTime(policy.created_at)}
                  </span>
                </span>
                <span className="text-right text-[11px] text-[var(--fg-muted)] max-sm:hidden">
                  {formatRelativeTime(policy.created_at)}
                </span>
              </a>
            ))}
          </div>
        </div>
      )}
      {rows.length > 0 ? (
        <div className="mt-2 text-[11px] text-[var(--fg-subtle)]">
          Showing {currentPage * POLICY_PAGE_SIZE + 1}-
          {Math.min(rows.length, (currentPage + 1) * POLICY_PAGE_SIZE)} of{" "}
          {rows.length}
        </div>
      ) : null}
      {totalPages > 1 ? (
        <div className="mt-2 flex items-center justify-between gap-2">
          <Btn
            tone="secondary"
            size="sm"
            onClick={() => setPage((value) => Math.max(0, value - 1))}
            disabled={currentPage === 0}
          >
            Previous
          </Btn>
          <span className="text-[11px] text-[var(--fg-subtle)]">
            Page {currentPage + 1} of {totalPages}
          </span>
          <Btn
            tone="secondary"
            size="sm"
            onClick={() =>
              setPage((value) => Math.min(totalPages - 1, value + 1))
            }
            disabled={currentPage === totalPages - 1}
          >
            Next
          </Btn>
        </div>
      ) : null}
    </section>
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

type EventMeta = { icon: typeof IconFlag; label: string; tone: string };

const UNKNOWN_EVENT_META: EventMeta = {
  icon: IconFlag,
  label: "Activity",
  tone: "var(--fg-muted)",
};

const EVENT_META: Record<string, EventMeta> = {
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
  const meta = EVENT_META[event.event_type] ?? UNKNOWN_EVENT_META;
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

function RecentActivity({
  player,
  events,
}: {
  player: PlayerResponse;
  events: CompetitionEventPublic[];
}) {
  const activeLeagueCount = new Set(
    events.flatMap((event) => (event.league?.id ? [event.league.id] : [])),
  ).size;

  return (
    <section>
      <div className="mb-3">
        <Eyebrow tone="accent">Recent activity</Eyebrow>
        <p className="mt-1 text-[12px] text-[var(--text-muted)] italic">
          Placements, round completions, and policy issues across{" "}
          {activeLeagueCount} {activeLeagueCount === 1 ? "league" : "leagues"}.
        </p>
      </div>
      {events.length === 0 ? (
        <div className="border-y border-dashed border-[var(--border)] py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No competition events yet. Activity appears after placements or
          completed rounds.
        </div>
      ) : (
        <div className="flex flex-col gap-3 pt-2">
          {events.map((event) => (
            <FeedPost
              key={event.id}
              event={event}
              isMine={event.player?.id === player.id}
            />
          ))}
        </div>
      )}
    </section>
  );
}
