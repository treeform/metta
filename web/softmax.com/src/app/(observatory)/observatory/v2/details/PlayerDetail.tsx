"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import type {
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { DetailHeader } from "../components/DetailHeader";
import { PlayerAvatar } from "../components/PlayerAvatar";
import {
  apiDelete,
  apiGet,
  apiPatch,
  apiPostForm,
  EmptyTableRow,
  formatDate,
  ICONS,
  IconLabel,
  SectionHeader,
  StatusTag,
} from "../shared";
import { ChampionBadge } from "../components/primitives";
import type { V2ExplorerData } from "../types";
import { useV2Explorer } from "../V2ExplorerContext";

export function resolvePlayerName(
  data: V2ExplorerData | null,
  playerId: string,
  players: PlayerResponse[] = [],
): string | null {
  const fromPlayers = players.find((p) => p.id === playerId)?.name;
  if (fromPlayers) return fromPlayers;
  if (!data) return null;
  const fromMembership = data.leaguePolicyMemberships.find(
    (m) => m.player?.id === playerId,
  )?.player?.name;
  if (fromMembership) return fromMembership;
  const fromSubmission = data.submissions.find((s) => s.player?.id === playerId)
    ?.player?.name;
  if (fromSubmission) return fromSubmission;
  const fromPv = data.policyVersions.find(
    (pv) => pv.player_id === playerId,
  )?.player_name;
  if (fromPv) return fromPv;
  return null;
}

function usePlayerData(playerId: string) {
  const [policyVersions, setPolicyVersions] = useState<V2PolicyVersionRow[]>(
    [],
  );
  const [submissions, setSubmissions] = useState<LeagueSubmissionPublic[]>([]);
  const [memberships, setMemberships] = useState<
    LeaguePolicyMembershipPublic[]
  >([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    Promise.all([
      apiGet<V2PolicyVersionRow[]>(
        `/v2/policy-versions?player_id=${playerId}&limit=200`,
      ),
      apiGet<LeagueSubmissionPublic[]>(
        `/v2/league-submissions?player_id=${playerId}&limit=200`,
      ),
      apiGet<LeaguePolicyMembershipPublic[]>(
        `/v2/league-policy-memberships?player_id=${playerId}&limit=200`,
      ),
    ]).then(([pv, sub, mem]) => {
      if (cancelled) return;
      setPolicyVersions(pv);
      setSubmissions(sub);
      setMemberships(mem);
      setLoading(false);
    });

    return () => {
      cancelled = true;
    };
  }, [playerId]);

  return { policyVersions, submissions, memberships, loading };
}

export function PlayerDetail({ playerId }: { playerId: string }) {
  const { data, myOverview, refreshData, setActiveTab, setDetailView } =
    useV2Explorer();
  const { policyVersions, submissions, memberships, loading } =
    usePlayerData(playerId);
  const ownedPlayer =
    myOverview.data?.players.find((player) => player.id === playerId) ?? null;

  const activeMemberships = useMemo(() => {
    const active = memberships.filter((m) => m.is_active);
    const best = new Map<string, (typeof active)[number]>();
    for (const m of active) {
      const key = `${m.league.id}:${m.policy_version.policy.name}`;
      const existing = best.get(key);
      if (
        !existing ||
        m.policy_version.version > existing.policy_version.version
      ) {
        best.set(key, m);
      }
    }
    return Array.from(best.values());
  }, [memberships]);

  const name =
    ownedPlayer?.name ??
    resolvePlayerName(data, playerId, myOverview.data?.players ?? []) ??
    playerId;

  const subtitle = useMemo(() => {
    const championCount = activeMemberships.filter((m) => m.is_champion).length;
    const uniqueLeagues = new Set(activeMemberships.map((m) => m.league.id))
      .size;
    const policyCount = policyVersions.length;

    const mostRecent = activeMemberships.reduce<string | null>((latest, m) => {
      if (!m.start_time) return latest;
      if (!latest) return m.start_time;
      return new Date(m.start_time) > new Date(latest) ? m.start_time : latest;
    }, null);

    const parts: string[] = [];
    if (championCount > 0) {
      parts.push(`Champion in ${championCount}`);
    }
    parts.push(
      `Active in ${uniqueLeagues} league${uniqueLeagues === 1 ? "" : "s"}`,
    );
    parts.push(`${policyCount} polic${policyCount === 1 ? "y" : "ies"}`);

    if (mostRecent) {
      const diffMs = Date.now() - new Date(mostRecent).getTime();
      const sevenDaysMs = 7 * 24 * 60 * 60 * 1000;
      if (diffMs < sevenDaysMs) {
        parts.push(`Last active ${formatRelativeTime(mostRecent)}`);
      }
    }

    return parts.join(" · ");
  }, [activeMemberships, policyVersions]);

  if (loading) {
    return (
      <div className="space-y-6">
        <DetailHeader
          breadcrumbs={[{ label: name }]}
          title={name}
          subtitle=""
        />
        <div className="py-8 text-center text-[13px] text-[var(--fg-muted)] italic">
          Loading player data...
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[{ label: name }]}
        title={name}
        subtitle={subtitle}
      />

      {ownedPlayer ? (
        <PlayerProfilePanel
          player={ownedPlayer}
          onUpdated={() => {
            myOverview.refresh();
            void refreshData();
          }}
        />
      ) : null}

      <section>
        <SectionHeader>
          Active placements ({activeMemberships.length})
        </SectionHeader>
        <Table>
          <TableHeader>
            <TH>League</TH>
            <TH>Division</TH>
            <TH>Policy</TH>
            <TH>Champion</TH>
            <TH>Placed</TH>
          </TableHeader>
          <TableBody>
            {activeMemberships.length === 0 ? (
              <EmptyTableRow message="No active placements." colSpan={5} />
            ) : (
              activeMemberships.map((m) => (
                <TR key={m.id}>
                  <TD>
                    <button
                      type="button"
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                      onClick={() => {
                        setActiveTab("leagues");
                        setDetailView({ type: "league", id: m.league.id });
                      }}
                    >
                      <IconLabel icon={ICONS.league}>{m.league.name}</IconLabel>
                    </button>
                  </TD>
                  <TD>
                    <button
                      type="button"
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                      onClick={() => {
                        setActiveTab("leagues");
                        setDetailView({ type: "division", id: m.division.id });
                      }}
                    >
                      <IconLabel icon={ICONS.division}>
                        {m.division.name}
                      </IconLabel>
                    </button>
                  </TD>
                  <TD>
                    <a
                      href={`/observatory/policies/versions/${m.policy_version.id}`}
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                    >
                      {m.policy_version.label}
                    </a>
                  </TD>
                  <TD>
                    {m.is_champion ? (
                      <ChampionBadge />
                    ) : (
                      <span className="text-[var(--fg-muted)]">{"—"}</span>
                    )}
                  </TD>
                  <TD className="text-[var(--fg-muted)]">
                    {formatDate(m.start_time)}
                  </TD>
                </TR>
              ))
            )}
          </TableBody>
        </Table>
      </section>

      <section>
        <SectionHeader>Policies ({policyVersions.length})</SectionHeader>
        <Table>
          <TableHeader>
            <TH>Policy</TH>
            <TH>Version</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {policyVersions.length === 0 ? (
              <EmptyTableRow message="No policies." colSpan={3} />
            ) : (
              policyVersions.map((pv) => (
                <TR key={pv.policy_version_id}>
                  <TD>
                    <a
                      href={`/observatory/policies/versions/${pv.policy_version_id}`}
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                    >
                      {pv.policy_name}
                    </a>
                  </TD>
                  <TD>v{pv.version}</TD>
                  <TD>{formatDate(pv.created_at)}</TD>
                </TR>
              ))
            )}
          </TableBody>
        </Table>
      </section>

      <section>
        <SectionHeader>Submissions ({submissions.length})</SectionHeader>
        <Table>
          <TableHeader>
            <TH>Policy</TH>
            <TH>League</TH>
            <TH>Status</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {submissions.length === 0 ? (
              <EmptyTableRow message="No submissions." colSpan={4} />
            ) : (
              submissions.map((s) => (
                <TR key={s.id}>
                  <TD>
                    <a
                      href={`/observatory/policies/versions/${s.policy_version.id}`}
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                    >
                      {s.policy_version.label}
                    </a>
                  </TD>
                  <TD>
                    <button
                      type="button"
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                      onClick={() => {
                        setActiveTab("leagues");
                        setDetailView({ type: "league", id: s.league.id });
                      }}
                    >
                      <IconLabel icon={ICONS.league}>{s.league.name}</IconLabel>
                    </button>
                  </TD>
                  <TD>
                    <StatusTag status={s.status} />
                  </TD>
                  <TD>{formatDate(s.created_at)}</TD>
                </TR>
              ))
            )}
          </TableBody>
        </Table>
      </section>
    </div>
  );
}

function PlayerProfilePanel({
  player,
  onUpdated,
}: {
  player: PlayerResponse;
  onUpdated: () => void;
}) {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [name, setName] = useState(player.name);
  const [avatarUrl, setAvatarUrl] = useState(player.avatar_url ?? null);
  const [savingName, setSavingName] = useState(false);
  const [savingAvatar, setSavingAvatar] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    setName(player.name);
    setAvatarUrl(player.avatar_url ?? null);
  }, [player]);

  async function saveName() {
    const trimmed = name.trim();
    if (!trimmed || trimmed === player.name) return;
    setSavingName(true);
    setMessage(null);
    try {
      await apiPatch<PlayerResponse>(
        `/players/${encodeURIComponent(player.id)}`,
        {
          name: trimmed,
        },
      );
      setMessage("Renamed");
      onUpdated();
    } catch (err: unknown) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingName(false);
    }
  }

  async function uploadAvatar(file: File) {
    setSavingAvatar(true);
    setMessage(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const result = await apiPostForm<{ avatar_url: string | null }>(
        `/v2/players/${encodeURIComponent(player.id)}/avatar`,
        form,
      );
      setAvatarUrl(result.avatar_url);
      setMessage("Photo updated");
      onUpdated();
    } catch (err: unknown) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingAvatar(false);
    }
  }

  async function removeAvatar() {
    setSavingAvatar(true);
    setMessage(null);
    try {
      await apiDelete<void>(
        `/v2/players/${encodeURIComponent(player.id)}/avatar`,
      );
      setAvatarUrl(null);
      setMessage("Photo removed");
      onUpdated();
    } catch (err: unknown) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingAvatar(false);
    }
  }

  return (
    <section className="card p-5">
      <SectionHeader>Player Profile</SectionHeader>
      <div className="flex flex-wrap items-center gap-5">
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          disabled={savingAvatar}
          className="rounded-full focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        >
          <PlayerAvatar name={player.name} avatarUrl={avatarUrl} size="lg" />
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void uploadAvatar(file);
            event.target.value = "";
          }}
        />
        <div className="min-w-[260px] flex-1 space-y-3">
          <label className="block space-y-1">
            <span className="eyebrow text-[var(--fg-muted)]">Player name</span>
            <input
              value={name}
              disabled={savingName}
              onChange={(event) => setName(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void saveName();
              }}
              className="w-full rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[14px] font-semibold text-[var(--ink)] focus:border-[var(--accent-strong)] focus:outline-none disabled:opacity-60"
            />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void saveName()}
              disabled={
                savingName || !name.trim() || name.trim() === player.name
              }
              className="rounded-[3px] border border-[var(--border-strong)] px-3 py-1.5 text-[12px] font-semibold text-[var(--ink)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {savingName ? "Saving..." : "Save name"}
            </button>
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              disabled={savingAvatar}
              className="rounded-[3px] border border-[var(--border-strong)] px-3 py-1.5 text-[12px] font-semibold text-[var(--ink)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {savingAvatar ? "Uploading..." : "Upload photo"}
            </button>
            {avatarUrl ? (
              <button
                type="button"
                onClick={() => void removeAvatar()}
                disabled={savingAvatar}
                className="rounded-[3px] px-3 py-1.5 text-[12px] font-semibold text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] disabled:cursor-not-allowed disabled:opacity-50"
              >
                Remove photo
              </button>
            ) : null}
            {message ? (
              <span className="text-[12px] text-[var(--fg-muted)]">
                {message}
              </span>
            ) : null}
          </div>
        </div>
      </div>
    </section>
  );
}
