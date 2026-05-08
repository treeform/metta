"use client";

import { useMemo, useState } from "react";

import type {
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { Btn, Eyebrow } from "./components/primitives";
import {
  InPlacementsCard,
  RankedCard,
  SubmitCard,
} from "./components/LeagueCards";
import { TheMoment } from "./components/TheMoment";
import { useLeagueLadders } from "./hooks/useLeagueLadders";
import type { MyOverview } from "./hooks/useMyOverview";
import { apiPost } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";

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
  onSubmitted,
  onPlayerCreated,
}: {
  my: MyOverview | null;
  loading: boolean;
  error: Error | null;
  selectedPlayer: PlayerResponse | null;
  leagues: LeaguePublic[];
  onSubmitted: () => void;
  onPlayerCreated: (p: PlayerResponse) => void;
}) {
  if (loading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-[var(--text-muted)]">
        Loading...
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
    <div className="mx-auto grid max-w-[1280px] grid-cols-1 gap-10 px-4 pt-0 pb-8 md:grid-cols-[minmax(0,1fr)_340px] md:px-8 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="max-w-[580px] min-w-0">
        <TheMoment />
      </div>
      <div className="min-h-[calc(100dvh-2.75rem-1px-4rem)] min-w-0 pl-6">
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
          className="flex-1 rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[14px] focus-visible:border-[var(--accent-strong)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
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

const ACCENT_COLORS = [
  "color-mix(in srgb, #4a78b5 50%, var(--bg))",
  "color-mix(in srgb, var(--ink-terracotta) 45%, var(--bg))",
  "color-mix(in srgb, var(--ink-sage) 50%, var(--bg))",
  "color-mix(in srgb, var(--ink-gold, var(--cta)) 45%, var(--bg))",
];

function accentForId(id: string): string {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) | 0;
  return ACCENT_COLORS[Math.abs(h) % ACCENT_COLORS.length];
}

type LeagueCardEntry = {
  league: LeaguePublic;
  variant: "ranked" | "placing" | "not_entered";
  membership: LeaguePolicyMembershipPublic | null;
  submission: LeagueSubmissionPublic | null;
  stale?: boolean;
};

function entryKey(entry: LeagueCardEntry): string {
  return entry.membership?.id ?? entry.submission?.id ?? entry.league.id;
}

function policyVersionOf(entry: LeagueCardEntry) {
  return (
    entry.membership?.policy_version ?? entry.submission?.policy_version ?? null
  );
}

function policyNameOf(entry: LeagueCardEntry): string | null {
  return policyVersionOf(entry)?.policy.name ?? null;
}

function compareLeagueCreatedAtNewestFirst(a: LeaguePublic, b: LeaguePublic) {
  const createdAtDiff =
    new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  if (createdAtDiff !== 0) return createdAtDiff;
  return a.name.localeCompare(b.name);
}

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
  const { data: explorerData } = useV2Explorer();
  const divisionLastCompleted = useMemo(() => {
    const m = new Map<string, string>();
    for (const r of explorerData.rounds) {
      if (r.status !== "completed" || !r.completed_at) continue;
      const prev = m.get(r.division.id);
      if (!prev || r.completed_at > prev) m.set(r.division.id, r.completed_at);
    }
    return m;
  }, [explorerData.rounds]);

  const entries = useMemo<LeagueCardEntry[]>(() => {
    const result: LeagueCardEntry[] = [];
    const leaguesWithEntry = new Set<string>();

    // Per league, keep only the newest version per policy name.
    // Leaderboard scores are per-player (not per-version), so older
    // versions would show duplicate scores and clutter the sidebar.
    const best = new Map<string, LeaguePolicyMembershipPublic>();
    for (const m of memberships) {
      if (!m.is_active) continue;
      if (m.player?.id !== player.id) continue;
      const key = `${m.league.id}:${m.policy_version.policy.name}`;
      const prev = best.get(key);
      if (!prev || m.policy_version.version > prev.policy_version.version) {
        best.set(key, m);
      }
    }
    const fourteenDaysAgo = new Date(
      Date.now() - 14 * 24 * 60 * 60 * 1000,
    ).toISOString();
    for (const m of best.values()) {
      const lastRound = divisionLastCompleted.get(m.division.id);
      const recencyDate = lastRound ?? m.created_at;
      const stale = recencyDate < fourteenDaysAgo;
      result.push({
        league: m.league,
        variant: "ranked",
        membership: m,
        submission: null,
        stale,
      });
      leaguesWithEntry.add(m.league.id);
    }
    for (const s of submissions) {
      if (s.player?.id !== player.id) continue;
      if (s.status !== "pending" && s.status !== "processing") continue;
      if (leaguesWithEntry.has(s.league.id)) continue;
      result.push({
        league: s.league,
        variant: "placing",
        membership: null,
        submission: s,
      });
      leaguesWithEntry.add(s.league.id);
    }
    for (const league of leagues) {
      if (leaguesWithEntry.has(league.id)) continue;
      result.push({
        league,
        variant: "not_entered",
        membership: null,
        submission: null,
      });
    }
    function lastCompletedAt(entry: LeagueCardEntry): string {
      const divId = entry.membership?.division.id;
      return (divId && divisionLastCompleted.get(divId)) ?? "";
    }

    return result.sort((a, b) => {
      const order = { ranked: 0, placing: 1, not_entered: 2 } as const;
      const diff = order[a.variant] - order[b.variant];
      if (diff !== 0) return diff;

      const aTime = lastCompletedAt(a);
      const bTime = lastCompletedAt(b);
      if (aTime !== bTime) return bTime > aTime ? 1 : -1;

      if (a.variant === "not_entered" && b.variant === "not_entered") {
        return compareLeagueCreatedAtNewestFirst(a.league, b.league);
      }

      return a.league.name.localeCompare(b.league.name);
    });
  }, [player.id, leagues, memberships, submissions, divisionLastCompleted]);

  const leagueIds = useMemo(
    () => [...new Set(entries.map((e) => e.league.id))],
    [entries],
  );
  const laddersState = useLeagueLadders(leagueIds);

  const latestLabels = useMemo(() => {
    const best = new Map<string, { version: number; label: string }>();
    for (const p of policies) {
      if (p.player_id !== player.id && p.player_id != null) continue;
      const prev = best.get(p.policy_name);
      if (!prev || p.version > prev.version) {
        best.set(p.policy_name, {
          version: p.version,
          label: p.policy_name,
        });
      }
    }
    return best;
  }, [policies, player.id]);

  function renderCard(entry: LeagueCardEntry, hideName?: boolean) {
    if (entry.variant === "ranked" && entry.membership) {
      const policyName = entry.membership.policy_version.policy.name;
      const latest = latestLabels.get(policyName);
      return (
        <RankedCard
          league={entry.league}
          player={player}
          membership={entry.membership}
          hideName={hideName}
          displayLabel={latest?.label}
        />
      );
    }
    if (entry.variant === "placing" && entry.submission) {
      return (
        <InPlacementsCard
          league={entry.league}
          submission={entry.submission}
          hideName={hideName}
        />
      );
    }
    return (
      <SubmitCard
        league={entry.league}
        player={player}
        policies={policies}
        onSubmitted={onSubmitted}
      />
    );
  }

  const activeEntries = useMemo(
    () =>
      entries.filter(
        (e) => !e.stale && (e.variant === "ranked" || e.variant === "placing"),
      ),
    [entries],
  );
  const staleEntries = useMemo(
    () => entries.filter((e) => e.stale && e.variant === "ranked"),
    [entries],
  );
  const availableEntries = useMemo(
    () => entries.filter((e) => e.variant === "not_entered"),
    [entries],
  );
  const [showAllAvailable, setShowAllAvailable] = useState(false);
  const visibleAvailable = showAllAvailable
    ? availableEntries
    : availableEntries.slice(0, 3);

  return (
    <section>
      <div style={{ marginTop: 22, marginBottom: 24 }}>
        <h3
          className="text-[18px] font-[var(--font-serif)] text-[var(--fg-muted)] italic"
          style={{ lineHeight: 1 }}
        >
          Your Standings
        </h3>
      </div>
      {activeEntries.length === 0 && staleEntries.length === 0 ? (
        <div className="rounded-[4px] border border-dashed border-[var(--border)] px-4 py-6 text-center text-[12px] text-[var(--text-muted)] italic">
          No active standings yet.
        </div>
      ) : laddersState.loading ? (
        <div className="flex flex-col gap-2">
          {activeEntries.map((entry) => (
            <div
              key={entryKey(entry)}
              className="standing-card animate-pulse px-3 py-4"
            >
              <div className="h-3 w-2/3 rounded bg-[var(--surface-alt)]" />
              <div className="mt-2 h-4 w-1/2 rounded bg-[var(--surface-alt)]" />
              <div className="mt-2 h-3 w-1/3 rounded bg-[var(--surface-alt)]" />
            </div>
          ))}
        </div>
      ) : (
        <div className="flex flex-col pb-8">
          {activeEntries.map((entry, i) => {
            const name = policyNameOf(entry);
            const prevName = i > 0 ? policyNameOf(activeEntries[i - 1]) : null;
            const sameGroupAsPrev = name != null && name === prevName;
            const accent = name
              ? accentForId(name)
              : accentForId(entry.league.id);
            return (
              <div
                key={entryKey(entry)}
                style={{ paddingTop: i > 0 && !sameGroupAsPrev ? 24 : 0 }}
              >
                <div
                  className="standing-card"
                  style={
                    {
                      borderLeft: `2px solid ${accent}`,
                      paddingLeft: 12,
                      "--accent-bar": accent,
                    } as React.CSSProperties
                  }
                >
                  {renderCard(entry, sameGroupAsPrev)}
                </div>
              </div>
            );
          })}
          {staleEntries.length > 0 && (
            <div style={{ paddingTop: activeEntries.length > 0 ? 32 : 0 }}>
              <p className="mb-2 text-[11px] tracking-wide text-[var(--text-muted)] uppercase">
                Inactive
              </p>
              <div className="flex flex-col gap-1">
                {staleEntries.map((entry) => (
                  <div
                    key={entryKey(entry)}
                    className="flex items-baseline gap-2 py-1 text-[13px] text-[var(--text-muted)]"
                  >
                    <span>{entry.league.name}</span>
                    <span className="text-[11px] opacity-60">
                      {entry.league.game.name}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {availableEntries.length > 0 && (
        <>
          <h3 className="mt-8 mb-3 text-[13px] font-[var(--font-serif)] text-[var(--fg-muted)] italic">
            Available leagues
          </h3>
          <div>
            {visibleAvailable.map((entry) => (
              <AvailableLeagueRow
                key={entryKey(entry)}
                entry={entry}
                onSubmitted={onSubmitted}
                player={player}
                policies={policies}
              />
            ))}
          </div>
          {availableEntries.length > 3 && !showAllAvailable && (
            <button
              type="button"
              onClick={() => setShowAllAvailable(true)}
              className="mt-2 text-[12px] text-[var(--accent-strong)] hover:underline"
            >
              Show {availableEntries.length - 3} more
            </button>
          )}
        </>
      )}
    </section>
  );
}

function AvailableLeagueRow({
  entry,
  onSubmitted,
  player,
  policies,
}: {
  entry: LeagueCardEntry;
  onSubmitted: () => void;
  player: PlayerResponse;
  policies: V2PolicyVersionRow[];
}) {
  const [submitting, setSubmitting] = useState(false);
  const latestPolicy = useMemo(() => {
    const own = policies.filter(
      (p) => p.player_id === player.id || p.player_id == null,
    );
    if (own.length === 0) return null;
    return own.reduce((a, b) =>
      new Date(b.created_at).getTime() > new Date(a.created_at).getTime()
        ? b
        : a,
    );
  }, [policies, player.id]);

  const handleEnter = async () => {
    if (!latestPolicy) return;
    setSubmitting(true);
    try {
      await apiPost("/v2/league-submissions", {
        league_id: entry.league.id,
        policy_version_id: latestPolicy.policy_version_id,
        player_id: player.id,
      });
      onSubmitted();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex items-center justify-between gap-3 border-b border-[var(--border-subtle)] py-2">
      <div className="min-w-0">
        <span className="text-[14px] font-[var(--font-serif)] text-[var(--ink)]">
          {entry.league.name}
        </span>
        <span className="ml-2 text-[11px] text-[var(--fg-muted)]">
          {entry.league.game.name}
        </span>
      </div>
      {latestPolicy ? (
        <button
          type="button"
          disabled={submitting}
          onClick={() => void handleEnter()}
          className="shrink-0 rounded border border-[var(--accent-strong)] px-2.5 py-1 text-[11px] font-semibold text-[var(--accent-strong)] transition-colors hover:bg-[var(--accent-strong)] hover:text-white disabled:opacity-50"
        >
          {submitting ? "…" : "Enter"}
        </button>
      ) : (
        <span className="text-[11px] text-[var(--fg-muted)] italic">
          No champion policy
        </span>
      )}
    </div>
  );
}
