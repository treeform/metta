"use client";

import { useEffect, useMemo, useState } from "react";

import type {
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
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
import {
  apiGet,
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
): string | null {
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
  const { data, setActiveTab, setDetailView } = useV2Explorer();
  const { policyVersions, submissions, memberships, loading } =
    usePlayerData(playerId);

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

  const name = resolvePlayerName(data, playerId) ?? playerId;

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
