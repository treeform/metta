"use client";

import { useMemo } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

import { DetailHeader } from "../components/DetailHeader";
import {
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

export function PlayerDetail({ playerId }: { playerId: string }) {
  const { data, setActiveTab, setDetailView } = useV2Explorer();

  const policyVersions = useMemo(
    () => data.policyVersions.filter((pv) => pv.player_id === playerId),
    [data.policyVersions, playerId],
  );
  const submissions = useMemo(
    () => data.submissions.filter((s) => s.player?.id === playerId),
    [data.submissions, playerId],
  );
  const memberships = useMemo(
    () => data.leaguePolicyMemberships.filter((m) => m.player?.id === playerId),
    [data.leaguePolicyMemberships, playerId],
  );
  const activeMemberships = useMemo(
    () => memberships.filter((m) => m.is_active),
    [memberships],
  );

  const name = resolvePlayerName(data, playerId) ?? playerId;

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: "You",
            onClick: () => {
              setDetailView(null);
              setActiveTab("you");
            },
          },
          { label: name },
        ]}
        title={name}
        subtitle={
          <>
            <span className="font-mono text-[11px]">{playerId}</span>
            <span>
              {policyVersions.length} polic
              {policyVersions.length === 1 ? "y" : "ies"}
            </span>
            <span>
              {submissions.length}{" "}
              {submissions.length === 1 ? "submission" : "submissions"}
            </span>
            <span>{activeMemberships.length} active placements</span>
          </>
        }
      />

      <section>
        <SectionHeader>
          Active placements ({activeMemberships.length})
        </SectionHeader>
        <Table>
          <TableHeader>
            <TH>Policy</TH>
            <TH>League / Division</TH>
            <TH>Placed</TH>
            <TH>Champion</TH>
          </TableHeader>
          <TableBody>
            {activeMemberships.length === 0 ? (
              <EmptyTableRow message="No active placements." colSpan={4} />
            ) : (
              activeMemberships.map((m) => (
                <TR key={m.id}>
                  <TD>
                    <a
                      href={`/observatory/policies/versions/${m.policy_version.id}`}
                      className="font-semibold text-[var(--ink)] hover:underline"
                      style={{ fontFamily: "var(--font-mono)" }}
                    >
                      {m.policy_version.label}
                    </a>
                  </TD>
                  <TD>
                    <button
                      type="button"
                      className="text-[var(--accent-strong)] hover:underline"
                      onClick={() => {
                        setActiveTab("leagues");
                        setDetailView({ type: "league", id: m.league.id });
                      }}
                    >
                      {m.league.name}
                    </button>
                    <span className="text-[var(--fg-muted)]"> : </span>
                    <button
                      type="button"
                      className="text-[var(--accent-strong)] hover:underline"
                      onClick={() => {
                        setActiveTab("leagues");
                        setDetailView({ type: "division", id: m.division.id });
                      }}
                    >
                      {m.division.name}
                    </button>
                  </TD>
                  <TD className="text-[var(--fg-muted)]">
                    {formatDate(m.start_time)}
                  </TD>
                  <TD>
                    {m.is_champion ? (
                      <ChampionBadge />
                    ) : (
                      <span className="text-[var(--fg-muted)]">—</span>
                    )}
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
                      className="font-semibold text-[var(--ink)] hover:underline"
                      style={{ fontFamily: "var(--font-mono)" }}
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
                      className="font-semibold text-[var(--ink)] hover:underline"
                      style={{ fontFamily: "var(--font-mono)" }}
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
