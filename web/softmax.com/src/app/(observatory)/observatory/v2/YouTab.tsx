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
    <div className="mx-auto grid max-w-[1280px] grid-cols-1 gap-6 px-8 py-8 md:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="max-w-[620px] min-w-0">
        <TheMoment player={selectedPlayer} memberships={my.memberships} />
      </div>
      <div className="min-h-[calc(100dvh-2.75rem-1px-4rem)] min-w-0 border-l border-[var(--border)] pl-6">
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
        <div className="flex flex-col gap-14">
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
