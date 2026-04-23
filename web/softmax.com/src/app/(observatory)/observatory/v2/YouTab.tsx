"use client";

import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";

import type {
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import {
  Btn,
  Chip,
  Eyebrow,
  StatusDot,
  toneForStatus,
} from "./components/primitives";
import {
  InPlacementsCard,
  RankedCard,
  SubmitCard,
} from "./components/LeagueCards";
import { useDivisionLeaderboard } from "./hooks/useDivisionLeaderboard";
import { useLeagueLadders } from "./hooks/useLeagueLadders";
import type { MyOverview } from "./hooks/useMyOverview";
import { useMyOverview } from "./hooks/useMyOverview";
import { apiPost, formatDate } from "./shared";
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
    <div className="space-y-8">
      <YouHeader
        players={players}
        selectedPlayer={selectedPlayer}
        memberships={myState.data?.memberships ?? []}
        submissions={myState.data?.submissions ?? []}
        onSelectPlayer={setSelectedPlayerId}
        onPlayerCreated={(p) => {
          setSelectedPlayerId(p.id);
          myState.refresh();
          void refreshData();
        }}
      />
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
    </div>
  );
}

function YouHeader({
  players,
  selectedPlayer,
  memberships,
  submissions,
  onSelectPlayer,
  onPlayerCreated,
}: {
  players: PlayerResponse[];
  selectedPlayer: PlayerResponse | null;
  memberships: LeaguePolicyMembershipPublic[];
  submissions: LeagueSubmissionPublic[];
  onSelectPlayer: (id: string) => void;
  onPlayerCreated: (p: PlayerResponse) => void;
}) {
  return (
    <div className="flex items-end justify-between gap-4 border-b border-[var(--border)] pb-3">
      <div>
        <h1 className="text-[32px] leading-none font-[var(--font-serif)] text-[var(--ink)]">
          You
        </h1>
        <WelcomeSubtitle
          selectedPlayer={selectedPlayer}
          memberships={memberships}
          submissions={submissions}
        />
      </div>
      {players.length > 0 ? (
        <PlayerSelector
          players={players}
          selectedPlayer={selectedPlayer}
          onSelectPlayer={onSelectPlayer}
          onPlayerCreated={onPlayerCreated}
        />
      ) : null}
    </div>
  );
}

function WelcomeSubtitle({
  selectedPlayer,
  memberships,
  submissions,
}: {
  selectedPlayer: PlayerResponse | null;
  memberships: LeaguePolicyMembershipPublic[];
  submissions: LeagueSubmissionPublic[];
}) {
  const primaryMembership = useMemo(() => {
    if (!selectedPlayer) return null;
    const mine = memberships.filter(
      (m) => m.is_active && m.player?.id === selectedPlayer.id,
    );
    return mine.find((m) => m.is_champion) ?? mine[0] ?? null;
  }, [selectedPlayer, memberships]);

  const primaryPlacing = useMemo(() => {
    if (!selectedPlayer) return null;
    return (
      submissions.find(
        (s) =>
          s.player?.id === selectedPlayer.id &&
          (s.status === "pending" || s.status === "processing"),
      ) ?? null
    );
  }, [selectedPlayer, submissions]);

  const leaderboard = useDivisionLeaderboard(
    primaryMembership?.division.id ?? null,
    { groupBy: "player" },
  );
  const rank = useMemo(() => {
    if (!primaryMembership || !selectedPlayer) return null;
    const idx = (leaderboard.data ?? []).findIndex(
      (e) => e.player_id === selectedPlayer.id,
    );
    return idx >= 0 ? idx + 1 : null;
  }, [leaderboard.data, primaryMembership, selectedPlayer]);

  const baseClass = "mt-1 text-[13px] text-[var(--text-muted)] italic";

  if (!selectedPlayer) {
    return <p className={baseClass}>Welcome.</p>;
  }

  if (primaryMembership) {
    const policyName = primaryMembership.policy_version.policy.name;
    const leagueName = primaryMembership.league.name;
    const divisionName = primaryMembership.division.name;
    return (
      <p className={baseClass}>
        Welcome, {selectedPlayer.name}. Your{" "}
        <span className="text-[var(--ink)]">{policyName}</span> policy is{" "}
        {rank != null ? (
          <>
            ranked <span className="text-[var(--ink)]">#{rank}</span> in{" "}
          </>
        ) : (
          "competing in "
        )}
        <span className="text-[var(--ink)]">{leagueName}</span>&rsquo;s{" "}
        <span className="text-[var(--ink)]">{divisionName}</span> division.
      </p>
    );
  }

  if (primaryPlacing) {
    const policyName = primaryPlacing.policy_version.policy.name;
    const leagueName = primaryPlacing.league.name;
    return (
      <p className={baseClass}>
        Welcome, {selectedPlayer.name}. Your{" "}
        <span className="text-[var(--ink)]">{policyName}</span> policy is in
        placements for <span className="text-[var(--ink)]">{leagueName}</span>.
      </p>
    );
  }

  return (
    <p className={baseClass}>
      Welcome, {selectedPlayer.name}. Submit a policy to enter a league.
    </p>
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
        className="inline-flex items-center gap-2 rounded-[4px] border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-[13px] text-[var(--ink)] hover:bg-[var(--surface-alt)]"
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
      <div className="card px-4 py-3 text-sm text-[var(--text-muted)]">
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
      <div className="card px-4 py-3 text-sm text-[var(--text-muted)]">
        No data.
      </div>
    );
  }

  if (my.players.length === 0) {
    return <NoPlayerPrompt onCreated={onPlayerCreated} />;
  }

  if (!selectedPlayer) {
    return (
      <div className="card px-4 py-3 text-sm text-[var(--text-muted)]">
        Select a player from the top-right dropdown.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-12 gap-8">
        <div className="col-span-7">
          <ActivityFeed
            submissions={my.submissions.filter(
              (s) => s.player?.id === selectedPlayer.id,
            )}
          />
        </div>
        <div className="col-span-5">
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
      <PolicyRack
        player={selectedPlayer}
        policyVersions={my.policyVersions}
        leagues={leagues}
        onSubmitted={onSubmitted}
      />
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
    <section className="card flex flex-col items-center gap-4 px-6 py-12 text-center">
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
      <div className="mb-3">
        <h2 className="text-[22px] text-[var(--ink)]">Your standings</h2>
      </div>
      {entries.length === 0 ? (
        <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No leagues yet.
        </div>
      ) : (
        <div className="flex flex-col gap-4">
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

type ActivityItem = {
  key: string;
  time: string;
  type: "Submission";
  status: string;
  title: string;
  detail: string;
};

function ActivityFeed({
  submissions,
}: {
  submissions: LeagueSubmissionPublic[];
}) {
  const { setActiveTab, setDetailView } = useV2Explorer();

  const items = useMemo<ActivityItem[]>(() => {
    return submissions
      .slice()
      .sort(
        (a, b) =>
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
      )
      .slice(0, 20)
      .map<ActivityItem>((s) => ({
        key: `s:${s.id}`,
        time: formatDate(s.created_at),
        type: "Submission",
        status: s.status,
        title: `${s.policy_version.label} · ${s.league.name}`,
        detail:
          s.status === "placed"
            ? "Placed into a division after cold-start match"
            : s.status === "pending"
              ? "Awaiting cold-start match to determine division"
              : s.status === "processing"
                ? "Cold-start match running"
                : s.status === "rejected"
                  ? "Submission rejected"
                  : s.status === "withdrawn"
                    ? "Submission withdrawn"
                    : `Status: ${s.status}`,
      }));
  }, [submissions]);

  return (
    <section>
      <div className="mb-3">
        <h2 className="text-[22px] text-[var(--ink)]">Recent activity</h2>
      </div>
      {items.length === 0 ? (
        <div className="card px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          No activity yet.
        </div>
      ) : (
        <ol className="relative ml-[6px] border-l border-[var(--border)]">
          {items.map((a) => {
            const sub = submissions.find((s) => `s:${s.id}` === a.key);
            return (
              <li key={a.key} className="relative py-3 pl-5">
                <span className="absolute top-5 -left-[7px] flex h-[13px] w-[13px] items-center justify-center rounded-full border border-[var(--border)] bg-[var(--bg)]">
                  <StatusDot status={a.status} />
                </span>
                <div className="mb-0.5 flex items-baseline gap-3">
                  <span className="eyebrow w-[128px] shrink-0 text-[var(--fg-muted)]">
                    {a.time}
                  </span>
                  <Eyebrow tone="accent">{a.type}</Eyebrow>
                  <Chip tone={toneForStatus(a.status)}>{a.status}</Chip>
                </div>
                <div className="text-[15px] leading-tight font-semibold text-[var(--ink)]">
                  {a.title}
                </div>
                <div className="mt-0.5 max-w-[540px] text-[13px] text-[var(--text-muted)] italic">
                  {a.detail}
                </div>
                <div className="mt-1.5 flex items-center gap-3 text-[11.5px]">
                  <button
                    type="button"
                    onClick={() => {
                      if (!sub) return;
                      setActiveTab("leagues");
                      setDetailView({ type: "league", id: sub.league.id });
                    }}
                    className="link-ink"
                  >
                    View league →
                  </button>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

function PolicyRack({
  player,
  policyVersions,
  leagues,
  onSubmitted,
}: {
  player: PlayerResponse;
  policyVersions: V2PolicyVersionRow[];
  leagues: LeaguePublic[];
  onSubmitted: () => void;
}) {
  const { setDetailView } = useV2Explorer();
  const [query, setQuery] = useState("");
  const [selectedPolicy, setSelectedPolicy] =
    useState<V2PolicyVersionRow | null>(null);
  const [selectedLeagueId, setSelectedLeagueId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const sorted = useMemo(
    () =>
      policyVersions
        .filter((p) => p.player_id === player.id || p.player_id == null)
        .slice()
        .sort(
          (a, b) =>
            new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
        ),
    [policyVersions, player.id],
  );
  const filtered = useMemo(() => {
    const trimmed = query.trim().toLowerCase();
    if (!trimmed) return sorted;
    return sorted.filter((p) =>
      [p.policy_name, `v${p.version}`, p.player_name ?? ""]
        .join(" ")
        .toLowerCase()
        .includes(trimmed),
    );
  }, [query, sorted]);
  const sortedLeagues = useMemo(
    () => leagues.slice().sort((a, b) => a.name.localeCompare(b.name)),
    [leagues],
  );

  const selectedLeague = useMemo(
    () =>
      sortedLeagues.find((league) => league.id === selectedLeagueId) ?? null,
    [sortedLeagues, selectedLeagueId],
  );
  const selectedPolicyUnbound = selectedPolicy && !selectedPolicy.player_id;
  const canSubmit = !!selectedPolicy && !!selectedLeague && !submitting;

  const closeModal = () => {
    setSelectedPolicy(null);
    setSelectedLeagueId("");
    setSubmitError(null);
  };

  const handleSubmit = async () => {
    if (!selectedPolicy || !selectedLeague) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await apiPost("/v2/league-submissions", {
        league_id: selectedLeague.id,
        policy_version_id: selectedPolicy.policy_version_id,
      });
      setSuccessMessage(
        `Submitted ${selectedPolicy.policy_name}:v${selectedPolicy.version} to ${selectedLeague.name}.`,
      );
      closeModal();
      onSubmitted();
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section>
      <div className="mb-3 flex items-end justify-between">
        <div>
          <h3 className="text-[16px] text-[var(--ink)]">Policy Uploads</h3>
          <p className="mt-1 text-[12px] text-[var(--fg-muted)] italic">
            Search {player.name}&apos;s checkpoints, then submit one into a
            league.
          </p>
        </div>
        <div className="flex flex-col items-end gap-1 text-right">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search policies..."
            className="w-[220px] rounded-[3px] border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[12px] text-[var(--fg)] focus:border-[var(--accent-strong)] focus:outline-none"
          />
          <span className="text-[12px] text-[var(--fg-muted)]">
            {sorted.length} total
          </span>
        </div>
      </div>
      {successMessage ? (
        <div className="mb-3 rounded border border-[rgba(110,128,80,0.28)] bg-[rgba(110,128,80,0.08)] px-3 py-2 text-[12px] text-[var(--streak)]">
          {successMessage}
        </div>
      ) : null}
      <div className="card divide-y divide-[var(--border)]">
        {filtered.length === 0 ? (
          <div className="px-4 py-6 text-center text-[13px] text-[var(--text-muted)] italic">
            {sorted.length === 0
              ? "No policies yet. Upload via the CLI."
              : "No policies match that search."}
          </div>
        ) : (
          <div className="max-h-[360px] divide-y divide-[var(--border)] overflow-y-auto">
            {filtered.map((p) => (
              <div
                key={p.policy_version_id}
                className="row flex items-center gap-3 px-4 py-3"
              >
                <div className="min-w-0 flex-1">
                  <div
                    className="truncate text-[11.5px] text-[var(--fg)]"
                    style={{ fontFamily: "var(--font-mono)" }}
                  >
                    {p.policy_name}
                  </div>
                  <div className="mt-0.5 flex items-center gap-2 text-[11px] text-[var(--fg-muted)]">
                    <span className="font-semibold text-[var(--accent-strong)]">
                      v{p.version}
                    </span>
                    <span>·</span>
                    <span>{formatDate(p.created_at)}</span>
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  <div className="flex items-center gap-2">
                    {p.player_id && p.player_name ? (
                      <button
                        type="button"
                        onClick={() =>
                          setDetailView({ type: "player", id: p.player_id! })
                        }
                      >
                        <Chip tone="info">{p.player_name}</Chip>
                      </button>
                    ) : (
                      <Chip tone="muted">unbound</Chip>
                    )}
                    <Btn
                      tone="secondary"
                      size="sm"
                      onClick={() => {
                        setSuccessMessage(null);
                        setSelectedLeagueId("");
                        setSubmitError(null);
                        setSelectedPolicy(p);
                      }}
                    >
                      Submit
                    </Btn>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {selectedPolicy ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[rgba(10,28,66,0.34)] p-4 backdrop-blur-[2px]"
          onClick={(event) => {
            if (event.target === event.currentTarget) closeModal();
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            className="card max-h-[calc(100vh-2rem)] w-[560px] max-w-[calc(100vw-2rem)] overflow-hidden"
          >
            <div className="flex items-start justify-between gap-4 border-b border-[var(--border)] px-5 py-4">
              <div>
                <Eyebrow>Submit Policy</Eyebrow>
                <h2 className="mt-1 text-[24px] leading-tight text-[var(--ink)]">
                  Choose a league
                </h2>
                <p className="mt-1 text-[13px] text-[var(--text-muted)] italic">
                  Submit this checkpoint and we&apos;ll place it into the right
                  division after its cold-start match.
                </p>
              </div>
              <Btn tone="ghost" size="sm" onClick={closeModal}>
                Close
              </Btn>
            </div>

            <div className="space-y-5 px-5 py-5">
              <div className="rounded-[4px] border border-[var(--border)] bg-[var(--surface-alt)] px-4 py-3">
                <div className="space-y-2">
                  <div>
                    <Eyebrow>Policy</Eyebrow>
                    <div
                      className="mt-1 text-[13px] text-[var(--ink)]"
                      style={{ fontFamily: "var(--font-mono)" }}
                    >
                      {selectedPolicy.policy_name}:v{selectedPolicy.version}
                    </div>
                  </div>
                  <div>
                    <Eyebrow>Player Association</Eyebrow>
                    <div className="mt-1 flex items-center gap-2">
                      <Chip tone="info">{player.name}</Chip>
                    </div>
                    <div className="mt-1 text-[11.5px] text-[var(--fg-muted)] italic">
                      {selectedPolicyUnbound
                        ? `This policy is unbound. It will be associated with ${player.name} on submit.`
                        : `This policy is bound to ${player.name}.`}
                    </div>
                  </div>
                </div>
              </div>

              <div>
                <div className="mb-2">
                  <Eyebrow>League</Eyebrow>
                  <div className="mt-1 text-[16px] text-[var(--ink)]">
                    Where should it compete?
                  </div>
                </div>
                {leagues.length === 0 ? (
                  <div className="rounded-[4px] border border-[var(--border)] px-4 py-4 text-[13px] text-[var(--text-muted)] italic">
                    No leagues available.
                  </div>
                ) : (
                  <div className="max-h-[280px] space-y-2 overflow-y-auto">
                    {sortedLeagues.map((league) => {
                      const active = league.id === selectedLeagueId;
                      return (
                        <label
                          key={league.id}
                          className={clsx(
                            "block cursor-pointer rounded-[4px] border px-4 py-3 transition-colors",
                            active
                              ? "border-[var(--accent-strong)] bg-[var(--accent-soft)]"
                              : "border-[var(--border)] hover:border-[var(--border-strong)]",
                          )}
                        >
                          <div className="flex items-center gap-3">
                            <input
                              type="radio"
                              name="league-submit"
                              className="accent-[var(--accent-strong)]"
                              checked={active}
                              onChange={() => setSelectedLeagueId(league.id)}
                            />
                            <div className="min-w-0 flex-1">
                              <div className="text-[15px] text-[var(--ink)]">
                                {league.name}
                              </div>
                              <div className="text-[11.5px] text-[var(--fg-muted)]">
                                {league.game.name} · {league.mod.name}
                              </div>
                            </div>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>

              {submitError ? (
                <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-[12px] text-[var(--err)]">
                  {submitError}
                </div>
              ) : null}
            </div>

            <div className="flex items-center justify-between gap-4 border-t border-[var(--border)] bg-[var(--surface-alt)] px-5 py-4">
              <div className="text-[11.5px] text-[var(--fg-muted)]">
                {selectedLeague ? (
                  <span>
                    Submit to{" "}
                    <span className="text-[var(--ink)]">
                      {selectedLeague.name}
                    </span>
                  </span>
                ) : (
                  <span>Select a league to continue.</span>
                )}
              </div>
              <div className="flex gap-2">
                <Btn
                  tone="ghost"
                  size="sm"
                  onClick={closeModal}
                  disabled={submitting}
                >
                  Cancel
                </Btn>
                <Btn
                  tone="primary"
                  size="sm"
                  onClick={() => void handleSubmit()}
                  disabled={!canSubmit}
                >
                  {submitting ? "Submitting…" : "Submit policy"}
                </Btn>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
