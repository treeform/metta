"use client";

import clsx from "clsx";
import { useEffect, useMemo, useState } from "react";

import type {
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
} from "@observatory/lib/api";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { PlayerAvatarEditor } from "../components/PlayerAvatarEditor";
import { Skeleton } from "../components/primitives";
import { VersionSparkline } from "../components/VersionSparkline";
import { apiPost, policyVersionDetailHref } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type PolicyLibraryRow = {
  policyId: string;
  policyName: string;
  playerId: string | null;
  latestVersion: V2PolicyVersionRow;
  versions: V2PolicyVersionRow[];
  memberships: LeaguePolicyMembershipPublic[];
  submissions: LeagueSubmissionPublic[];
  xpRequests: V2EpisodeRequestRow[];
};

const POLICY_LIBRARY_GRID =
  "grid grid-cols-[minmax(220px,1.35fr)_104px_132px_minmax(250px,1.2fr)_116px_minmax(230px,0.95fr)] gap-x-5";

function statusTone(status: string): string {
  if (status === "completed") return "text-[var(--ink-sage)]";
  if (status === "failed") return "text-[var(--err)]";
  if (status === "running") return "text-[var(--accent-strong)]";
  if (status === "pending" || status === "submitted") {
    return "text-[var(--accent-strong)]";
  }
  return "text-[var(--fg-muted)]";
}

function latestByCreatedAt<T extends { created_at: string }>(
  rows: T[],
): T | null {
  return rows.reduce<T | null>((latest, row) => {
    if (!latest) return row;
    return row.created_at > latest.created_at ? row : latest;
  }, null);
}

function uniqueLeaguesById(leagues: LeaguePublic[]): LeaguePublic[] {
  const seen = new Set<string>();
  const unique: LeaguePublic[] = [];
  for (const league of leagues) {
    if (seen.has(league.id)) continue;
    seen.add(league.id);
    unique.push(league);
  }
  return unique;
}

function membershipPolicyLabel(
  membership: LeaguePolicyMembershipPublic,
): string {
  return (
    membership.policy_version.label ??
    `${membership.policy_version.policy.name}:v${membership.policy_version.version}`
  );
}

function fallbackLeagueStatus(row: PolicyLibraryRow): string {
  const latestSubmission = latestByCreatedAt(row.submissions);
  if (latestSubmission) {
    if (latestSubmission.status === "pending") return "Awaiting placement";
    return latestSubmission.status.replace(/_/g, " ");
  }

  return "Not entered";
}

function xpStatus(row: PolicyLibraryRow): { label: string; status: string } {
  const latestRequest = latestByCreatedAt(row.xpRequests);
  if (!latestRequest) return { label: "No XP yet", status: "empty" };

  if (latestRequest.status === "running") {
    return { label: "Running", status: latestRequest.status };
  }
  if (latestRequest.status === "pending") {
    return { label: "Queued", status: latestRequest.status };
  }
  if (latestRequest.status === "completed") {
    return {
      label: `Complete ${formatRelativeTime(latestRequest.created_at)}`,
      status: latestRequest.status,
    };
  }
  return {
    label: latestRequest.status.replace(/_/g, " "),
    status: latestRequest.status,
  };
}

function LeagueStatusCell({ row }: { row: PolicyLibraryRow }) {
  const currentChampionMemberships = useMemo(
    () =>
      row.memberships
        .filter((m) => m.is_active && m.is_champion)
        .slice()
        .sort((a, b) => a.league.name.localeCompare(b.league.name)),
    [row.memberships],
  );
  const pendingSubmissions = useMemo(
    () =>
      row.submissions
        .filter((submission) =>
          ["pending", "processing"].includes(submission.status),
        )
        .slice()
        .sort((a, b) => b.created_at.localeCompare(a.created_at)),
    [row.submissions],
  );

  if (
    currentChampionMemberships.length === 0 &&
    pendingSubmissions.length === 0
  ) {
    return (
      <span className="text-[var(--fg-muted)]">
        {fallbackLeagueStatus(row)}
      </span>
    );
  }

  return (
    <div className="space-y-2">
      {currentChampionMemberships.map((membership) => (
        <div
          key={membership.id}
          className="border-l-2 border-[var(--accent-strong)] pl-2"
        >
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <span className="font-semibold text-[var(--fg)]">
              {membership.league.name}
            </span>
            <span className="champion-badge">Champion</span>
          </div>
          <div className="mt-0.5 text-[11px] text-[var(--fg-muted)]">
            {membership.division.name} · {membershipPolicyLabel(membership)}
          </div>
        </div>
      ))}
      {pendingSubmissions.map((submission) => (
        <div
          key={submission.id}
          className="border-l-2 border-[var(--ink-gold)] pl-2 text-[11px] text-[var(--fg-muted)]"
        >
          <span className="font-semibold text-[var(--fg)]">
            {submission.league.name}
          </span>{" "}
          awaiting placement
        </div>
      ))}
    </div>
  );
}

function ChampionActionCell({
  player,
  row,
  targetLeagues,
  onSubmitted,
}: {
  player: PlayerResponse;
  row: PolicyLibraryRow;
  targetLeagues: LeaguePublic[];
  onSubmitted: () => void;
}) {
  const currentChampionMemberships = useMemo(
    () =>
      row.memberships
        .filter((m) => m.is_active && m.is_champion)
        .slice()
        .sort((a, b) => a.league.name.localeCompare(b.league.name)),
    [row.memberships],
  );
  const pendingSubmissions = useMemo(
    () =>
      row.submissions
        .filter((submission) =>
          ["pending", "processing"].includes(submission.status),
        )
        .slice()
        .sort((a, b) => b.created_at.localeCompare(a.created_at)),
    [row.submissions],
  );
  const pendingLeagueIds = useMemo(
    () => new Set(pendingSubmissions.map((submission) => submission.league.id)),
    [pendingSubmissions],
  );
  const activeLeagueIds = useMemo(
    () =>
      new Set(
        row.memberships
          .filter((membership) => membership.is_active)
          .map((membership) => membership.league.id),
      ),
    [row.memberships],
  );
  const candidateLeagues = useMemo(
    () =>
      targetLeagues.filter(
        (league) =>
          !activeLeagueIds.has(league.id) && !pendingLeagueIds.has(league.id),
      ),
    [activeLeagueIds, pendingLeagueIds, targetLeagues],
  );
  const [selectedLeagueId, setSelectedLeagueId] = useState<string>(
    candidateLeagues[0]?.id ?? "",
  );
  const [pickerOpen, setPickerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (candidateLeagues.some((league) => league.id === selectedLeagueId)) {
      return;
    }
    setSelectedLeagueId(candidateLeagues[0]?.id ?? "");
  }, [candidateLeagues, selectedLeagueId]);

  async function submitAsChampion(leagueId = selectedLeagueId) {
    if (!leagueId) return;
    const selectedLeague = candidateLeagues.find(
      (league) => league.id === leagueId,
    );
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      await apiPost("/v2/league-submissions", {
        league_id: leagueId,
        policy_version_id: row.latestVersion.policy_version_id,
        player_id: player.id,
      });
      setSuccess(
        selectedLeague
          ? `Queued for ${selectedLeague.name}`
          : "Queued as champion",
      );
      onSubmitted();
    } catch (submitError: unknown) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : String(submitError),
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (candidateLeagues.length === 0) {
    if (pendingSubmissions.length > 0) {
      return (
        <span className="text-[12px] text-[var(--fg-muted)]">
          Placement pending
        </span>
      );
    }
    if (currentChampionMemberships.length > 0) {
      return (
        <span className="text-[12px] text-[var(--fg-muted)]">
          Current champion
        </span>
      );
    }
    if (activeLeagueIds.size > 0) {
      return (
        <span className="text-[12px] text-[var(--fg-muted)]">
          Already entered
        </span>
      );
    }
    return (
      <span className="text-[12px] text-[var(--fg-muted)]">
        No league target
      </span>
    );
  }

  const singleLeague =
    candidateLeagues.length === 1 ? candidateLeagues[0] : null;

  if (singleLeague) {
    return (
      <div className="space-y-0.5">
        <div className="truncate text-[11px] text-[var(--fg-muted)]">
          {singleLeague.name}
        </div>
        <button
          type="button"
          disabled={submitting}
          onClick={() => void submitAsChampion(singleLeague.id)}
          className="text-[12px] font-semibold text-[var(--accent-strong)] hover:underline disabled:cursor-not-allowed disabled:opacity-50"
        >
          {submitting ? "Saving..." : "Set champion"}
        </button>
        {error ? (
          <div className="text-[11px] text-[var(--err)]">{error}</div>
        ) : null}
        {success ? (
          <div className="text-[11px] text-[var(--streak)]">{success}</div>
        ) : null}
      </div>
    );
  }

  return (
    <div className="space-y-1">
      {!pickerOpen ? (
        <button
          type="button"
          onClick={() => setPickerOpen(true)}
          className="text-[12px] font-semibold text-[var(--accent-strong)] hover:underline"
        >
          Choose league
        </button>
      ) : (
        <div className="flex min-w-0 items-center gap-1.5">
          <select
            aria-label={`Champion league for ${row.policyName}`}
            value={selectedLeagueId}
            disabled={submitting}
            onChange={(event) => {
              setSelectedLeagueId(event.target.value);
              setError(null);
              setSuccess(null);
            }}
            className="h-7 min-w-0 flex-1 rounded-[3px] border border-[var(--border)] bg-[var(--surface)] px-2 text-[12px] text-[var(--ink)] disabled:opacity-60"
          >
            {candidateLeagues.map((league) => (
              <option key={league.id} value={league.id}>
                {league.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={submitting || !selectedLeagueId}
            onClick={() => void submitAsChampion()}
            className="h-7 shrink-0 rounded-[3px] border border-[var(--border)] px-2.5 text-[11px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? "Saving" : "Set"}
          </button>
        </div>
      )}
      <div className="text-[10.5px] text-[var(--fg-muted)]">
        latest v{row.latestVersion.version}
      </div>
      {error ? (
        <div className="text-[11px] text-[var(--err)]">{error}</div>
      ) : null}
      {success ? (
        <div className="text-[11px] text-[var(--streak)]">{success}</div>
      ) : null}
    </div>
  );
}

function ChampionLineup({
  memberships,
}: {
  memberships: LeaguePolicyMembershipPublic[];
}) {
  const sorted = useMemo(
    () =>
      memberships
        .slice()
        .sort((a, b) => a.league.name.localeCompare(b.league.name)),
    [memberships],
  );

  return (
    <div className="mt-5 bg-[var(--surface-alt)] px-4 py-3">
      <div className="grid gap-3 md:grid-cols-[150px_minmax(0,1fr)]">
        <div>
          <div className="text-[10px] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
            Champion Lineup
          </div>
          <div className="mt-1 text-[11px] text-[var(--fg-muted)]">
            Active league representatives
          </div>
        </div>
        {sorted.length === 0 ? (
          <div className="text-[13px] text-[var(--fg-muted)] italic">
            No league champions selected yet.
          </div>
        ) : (
          <div className="grid gap-x-6 gap-y-2 md:grid-cols-2">
            {sorted.map((membership) => (
              <div
                key={membership.id}
                className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-3 text-[12px]"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold text-[var(--fg)]">
                    {membership.league.name}
                  </div>
                  <div className="text-[11px] text-[var(--fg-muted)]">
                    {membership.division.name}
                  </div>
                </div>
                <div className="min-w-0 text-right">
                  <a
                    href={policyVersionDetailHref(membership.policy_version.id)}
                    className="block truncate font-semibold text-[var(--accent-strong)] hover:underline"
                  >
                    {membershipPolicyLabel(membership)}
                  </a>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function buildPolicyRows({
  player,
  policyVersions,
  memberships,
  submissions,
  xpRequests,
}: {
  player: PlayerResponse;
  policyVersions: V2PolicyVersionRow[];
  memberships: LeaguePolicyMembershipPublic[];
  submissions: LeagueSubmissionPublic[];
  xpRequests: V2EpisodeRequestRow[];
}): PolicyLibraryRow[] {
  const byPolicy = new Map<string, V2PolicyVersionRow[]>();
  for (const version of policyVersions) {
    if (version.player_id !== player.id && version.player_id != null) continue;
    const versions = byPolicy.get(version.policy_id) ?? [];
    versions.push(version);
    byPolicy.set(version.policy_id, versions);
  }

  return Array.from(byPolicy, ([policyId, versions]) => {
    const sortedVersions = [...versions].sort((a, b) => b.version - a.version);
    const latestVersion = sortedVersions[0];
    return {
      policyId,
      policyName: latestVersion.policy_name,
      playerId: latestVersion.player_id ?? null,
      latestVersion,
      versions: sortedVersions,
      memberships: memberships.filter(
        (m) =>
          m.player?.id === player.id && m.policy_version.policy.id === policyId,
      ),
      submissions: submissions.filter(
        (s) =>
          s.player?.id === player.id && s.policy_version.policy.id === policyId,
      ),
      xpRequests: xpRequests.filter((request) =>
        request.participants.some(
          (participant) =>
            participant.player_id === player.id &&
            participant.policy_id === policyId,
        ),
      ),
    };
  }).sort((a, b) => {
    const aChampion = a.memberships.some((m) => m.is_active && m.is_champion);
    const bChampion = b.memberships.some((m) => m.is_active && m.is_champion);
    if (aChampion !== bChampion) return aChampion ? -1 : 1;
    return b.latestVersion.created_at.localeCompare(a.latestVersion.created_at);
  });
}

function PlayerSection({
  player,
  showTopRule = false,
}: {
  player: PlayerResponse;
  showTopRule?: boolean;
}) {
  const {
    data,
    myOverview,
    refreshData,
    selectedPlayer,
    setActiveTab,
    setDetailView,
    setSelectedPlayerId,
  } = useV2Explorer();
  const [expandedPolicies, setExpandedPolicies] = useState<Set<string>>(
    () => new Set(),
  );
  const policyRows = useMemo(
    () =>
      buildPolicyRows({
        player,
        policyVersions: myOverview.data?.policyVersions ?? [],
        memberships: myOverview.data?.memberships ?? [],
        submissions: myOverview.data?.submissions ?? [],
        xpRequests: myOverview.data?.episodeRequests ?? [],
      }),
    [
      myOverview.data?.episodeRequests,
      myOverview.data?.memberships,
      myOverview.data?.policyVersions,
      myOverview.data?.submissions,
      player,
    ],
  );

  const runningXp = policyRows.reduce(
    (count, row) =>
      count +
      row.xpRequests.filter(
        (request) =>
          request.status === "pending" ||
          request.status === "submitted" ||
          request.status === "running",
      ).length,
    0,
  );
  const activeMemberships = policyRows.flatMap((row) =>
    row.memberships.filter((m) => m.is_active),
  );
  const championMemberships = activeMemberships.filter((m) => m.is_champion);
  const championLeagueIds = new Set(
    championMemberships.map((membership) => membership.league.id),
  );
  const leagueTargets = uniqueLeaguesById([
    ...championMemberships.map((membership) => membership.league),
    ...data.leagues.filter((league) => !championLeagueIds.has(league.id)),
  ]);
  const championSummary =
    championMemberships.length === 0
      ? "No league champions selected"
      : `${championMemberships.length} league champion${championMemberships.length === 1 ? "" : "s"} selected`;
  const isSelectedPlayer = selectedPlayer?.id === player.id;
  function toggleHistory(policyId: string) {
    setExpandedPolicies((current) => {
      const next = new Set(current);
      if (next.has(policyId)) {
        next.delete(policyId);
      } else {
        next.add(policyId);
      }
      return next;
    });
  }
  function switchToPlayerTab(tab: "leagues" | "episode-requests") {
    setSelectedPlayerId(player.id);
    setActiveTab(tab);
  }

  return (
    <section
      className={clsx(
        showTopRule ? "border-t border-[var(--border)] pt-8" : "pt-1",
      )}
    >
      <div className="border-l-[3px] border-[var(--accent-strong)] pl-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            <PlayerAvatarEditor
              player={player}
              onChanged={() => {
                myOverview.refresh();
                void refreshData();
              }}
            />
            <div className="min-w-0">
              <div className="text-[10px] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
                Player
              </div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                <h2 className="truncate text-[34px] leading-none font-[var(--font-serif)] font-semibold text-[var(--ink)]">
                  {player.name}
                </h2>
                {player.is_default ? (
                  <span className="champion-badge">Avatar</span>
                ) : null}
              </div>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-[var(--fg-muted)]">
                <span>{championSummary}</span>
                <span>
                  {activeMemberships.length} league placement
                  {activeMemberships.length === 1 ? "" : "s"}
                </span>
                <span>
                  {runningXp} XP job{runningXp === 1 ? "" : "s"} running
                </span>
              </div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setDetailView({ type: "player", id: player.id })}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1.5 text-[12px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)]"
            >
              View Player
            </button>
            <button
              type="button"
              disabled={isSelectedPlayer}
              onClick={() => setSelectedPlayerId(player.id)}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1.5 text-[12px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)] disabled:text-[var(--fg-muted)] disabled:opacity-70"
            >
              {isSelectedPlayer ? "Active Player" : "Use Player"}
            </button>
            <button
              type="button"
              onClick={() => switchToPlayerTab("leagues")}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1.5 text-[12px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)]"
            >
              Enter League
            </button>
            <button
              type="button"
              onClick={() => switchToPlayerTab("episode-requests")}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1.5 text-[12px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)]"
            >
              Generate XP
            </button>
          </div>
        </div>
        <ChampionLineup memberships={championMemberships} />
      </div>

      <div className="mt-7 overflow-x-auto">
        <div className="min-w-[860px]">
          <div className="mb-2 text-[10px] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
            Policy Library
          </div>
          <div
            className={`${POLICY_LIBRARY_GRID} items-end border-b border-[var(--border)] pb-1 text-[11px] font-medium tracking-[0.05em] text-[var(--fg-muted)] uppercase`}
          >
            <span>Policy</span>
            <span>Latest</span>
            <span>Trend</span>
            <span>League Play</span>
            <span>Free Play</span>
            <span>Champion</span>
          </div>
          {policyRows.length === 0 ? (
            <div className="py-6 text-[13px] text-[var(--fg-muted)] italic">
              No policies submitted for this player.
            </div>
          ) : (
            policyRows.map((row) => {
              const currentXpStatus = xpStatus(row);
              const historyOpen = expandedPolicies.has(row.policyId);
              return (
                <div key={row.policyId}>
                  <div
                    className={`${POLICY_LIBRARY_GRID} items-start border-b border-[rgba(0,0,0,0.06)] py-3 text-[13px] leading-tight`}
                  >
                    <div className="min-w-0">
                      <a
                        href={policyVersionDetailHref(
                          row.latestVersion.policy_version_id,
                        )}
                        className="block truncate text-[16px] font-[var(--font-serif)] font-semibold text-[var(--ink)] hover:underline"
                      >
                        {row.policyName}
                      </a>
                      <button
                        type="button"
                        onClick={() => toggleHistory(row.policyId)}
                        className="text-left text-[11px] text-[var(--fg-muted)] hover:text-[var(--fg)]"
                      >
                        {row.versions.length} version
                        {row.versions.length === 1 ? "" : "s"}
                        {row.versions.length > 1
                          ? historyOpen
                            ? " · hide history"
                            : " · history"
                          : ""}
                      </button>
                    </div>
                    <div className="pt-0.5">
                      <a
                        href={policyVersionDetailHref(
                          row.latestVersion.policy_version_id,
                        )}
                        className="font-medium text-[var(--accent-strong)] hover:underline"
                      >
                        v{row.latestVersion.version}
                      </a>
                      <div className="text-[11px] text-[var(--fg-muted)]">
                        {formatRelativeTime(row.latestVersion.created_at)}
                      </div>
                    </div>
                    <div className="pt-0.5">
                      <VersionSparkline row={row} />
                    </div>
                    <div className="pt-0.5 text-[var(--fg)]">
                      <LeagueStatusCell row={row} />
                    </div>
                    <div
                      className={`${statusTone(currentXpStatus.status)} pt-0.5`}
                    >
                      {currentXpStatus.label}
                    </div>
                    <div className="pt-0.5">
                      <ChampionActionCell
                        player={player}
                        row={row}
                        targetLeagues={leagueTargets}
                        onSubmitted={() => {
                          myOverview.refresh();
                          void refreshData();
                        }}
                      />
                    </div>
                  </div>
                  {historyOpen && row.versions.length > 1 ? (
                    <div className="border-b border-[rgba(0,0,0,0.06)] bg-[var(--surface-alt)] px-3 py-2">
                      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[var(--fg-muted)]">
                        {row.versions.slice(0, 8).map((version) => (
                          <a
                            key={version.policy_version_id}
                            href={policyVersionDetailHref(
                              version.policy_version_id,
                            )}
                            className="font-medium text-[var(--accent-strong)] hover:underline"
                          >
                            v{version.version}{" "}
                            <span className="font-normal text-[var(--fg-muted)]">
                              {formatRelativeTime(version.created_at)}
                            </span>
                          </a>
                        ))}
                        {row.versions.length > 8 ? (
                          <span>showing latest 8 of {row.versions.length}</span>
                        ) : null}
                      </div>
                    </div>
                  ) : null}
                </div>
              );
            })
          )}
        </div>
      </div>
    </section>
  );
}

function MyPlayersLoadingSkeleton() {
  return (
    <div className="space-y-8">
      <div className="max-w-[820px] border-b border-[var(--border)] pb-5">
        <Skeleton h={42} w={220} />
        <Skeleton h={14} w="min(100%, 420px)" className="mt-2" />
      </div>
      {Array.from({ length: 2 }).map((_, section) => (
        <section
          key={section}
          className="border-t border-[var(--border-strong)] pt-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <Skeleton h={48} w={48} className="!rounded-full" />
              <div>
                <Skeleton h={30} w={180} />
                <div className="mt-2 flex flex-wrap gap-3">
                  <Skeleton h={13} w={130} />
                  <Skeleton h={13} w={100} />
                  <Skeleton h={13} w={110} />
                </div>
              </div>
            </div>
            <div className="flex gap-2">
              <Skeleton h={32} w={92} className="!rounded-sm" />
              <Skeleton h={32} w={92} className="!rounded-sm" />
              <Skeleton h={32} w={92} className="!rounded-sm" />
            </div>
          </div>
          <div className="mt-5 min-w-[760px] space-y-3 overflow-hidden">
            <Skeleton h={14} w="100%" />
            {Array.from({ length: 4 }).map((_, row) => (
              <div
                key={row}
                className="grid grid-cols-[minmax(180px,1.25fr)_132px_150px_minmax(230px,1.2fr)_130px_190px] gap-3 border-b border-[rgba(0,0,0,0.06)] py-3"
              >
                <Skeleton h={18} w={150} />
                <Skeleton h={18} w={76} />
                <Skeleton h={18} w={100} />
                <Skeleton h={18} w={132} />
                <Skeleton h={18} w={86} />
                <Skeleton h={18} w={92} />
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

export function MyPlayersTab() {
  const { myOverview } = useV2Explorer();
  const players = myOverview.data?.players ?? [];
  const sortedPlayers = useMemo(
    () =>
      [...players].sort((a, b) => {
        if (a.is_default !== b.is_default) return a.is_default ? -1 : 1;
        return a.created_at.localeCompare(b.created_at);
      }),
    [players],
  );

  if (myOverview.loading) {
    return <MyPlayersLoadingSkeleton />;
  }

  if (myOverview.error) {
    return (
      <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-[13px] text-[var(--err)]">
        {myOverview.error.message}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="max-w-[820px] border-b border-[var(--border)] pb-5">
        <h1 className="text-[42px] leading-tight font-[var(--font-serif)] font-semibold text-[var(--ink)]">
          My Players
        </h1>
        <p className="mt-0.5 text-[13px] text-[var(--fg-muted)] italic">
          Your player library: avatars, champion policies, League Play status,
          and Free Play experience.
        </p>
      </div>

      {sortedPlayers.length === 0 ? (
        <div className="border-t border-[var(--border-strong)] py-8 text-[13px] text-[var(--fg-muted)] italic">
          No players yet.
        </div>
      ) : (
        sortedPlayers.map((player, index) => (
          <PlayerSection
            key={player.id}
            player={player}
            showTopRule={index > 0}
          />
        ))
      )}
    </div>
  );
}
