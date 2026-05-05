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
};

function policyVersionIdOf(entry: LeagueCardEntry): string | null {
  return (
    entry.membership?.policy_version.id ??
    entry.submission?.policy_version.id ??
    null
  );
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
  const divisionsWithRounds = useMemo(() => {
    const s = new Set<string>();
    for (const r of explorerData.rounds) {
      if (r.status === "completed") s.add(r.division.id);
    }
    return s;
  }, [explorerData.rounds]);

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
      if (a.variant === "ranked" && b.variant === "ranked") {
        const aScored = a.membership
          ? divisionsWithRounds.has(a.membership.division.id)
          : false;
        const bScored = b.membership
          ? divisionsWithRounds.has(b.membership.division.id)
          : false;
        if (aScored !== bScored) return aScored ? -1 : 1;
      }
      return a.league.name.localeCompare(b.league.name);
    });
  }, [player.id, leagues, memberships, submissions, divisionsWithRounds]);

  const leagueIds = useMemo(() => entries.map((e) => e.league.id), [entries]);
  const laddersState = useLeagueLadders(leagueIds);

  function renderCard(entry: LeagueCardEntry, hideName?: boolean) {
    if (entry.variant === "ranked" && entry.membership) {
      return (
        <RankedCard
          league={entry.league}
          player={player}
          membership={entry.membership}
          hideName={hideName}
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
        <div className="flex flex-col pb-8">
          {entries.map((entry, i) => {
            const pvId = policyVersionIdOf(entry);
            const prevPvId = i > 0 ? policyVersionIdOf(entries[i - 1]) : null;
            const sameGroupAsPrev = pvId != null && pvId === prevPvId;
            const accent = pvId
              ? accentForId(pvId)
              : accentForId(entry.league.id);
            return (
              <div
                key={entry.league.id}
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
        </div>
      )}
    </section>
  );
}
