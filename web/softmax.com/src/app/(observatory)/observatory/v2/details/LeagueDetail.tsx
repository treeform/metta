"use client";

import clsx from "clsx";
import { useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

import { DetailHeader } from "../components/DetailHeader";
import { SubmitPolicyForm } from "../components/SubmitPolicyForm";
import {
  EmptyTableRow,
  formatDate,
  ICONS,
  IconLabel,
  SectionHeader,
  StatusTag,
  titleize,
} from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type LeagueTab = "overview" | "submissions" | "standings";

export function LeagueDetail({ leagueId }: { leagueId: string }) {
  const { data, refreshData, setDetailView } = useV2Explorer();
  const [leagueTab, setLeagueTab] = useState<LeagueTab>("overview");

  const league = data.leagues.find((l) => l.id === leagueId);
  if (!league)
    return <div className="text-[var(--fg-muted)]">League not found</div>;

  const leagueDivisions = data.divisions.filter(
    (d) => d.league.id === league.id,
  );
  const leagueSubmissions = data.submissions.filter(
    (s) => s.league.id === league.id,
  );
  const allLeagueMemberships = data.leaguePolicyMemberships.filter(
    (p) => p.league.id === league.id,
  );
  const leaguePlacements = data.leaguePolicyMemberships.filter(
    (p) => p.league.id === league.id && p.is_active,
  );

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: league.game.name,
            icon: ICONS.game,
            onClick: () => setDetailView({ type: "game", id: league.game.id }),
          },
          { label: league.name, icon: ICONS.league },
        ]}
        title={league.name}
        subtitle={
          <>
            {league.mod.name} · {league.commissioner_key}
          </>
        }
      />

      <div className="flex gap-1 border-b border-[var(--border)]">
        {(["overview", "submissions", "standings"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setLeagueTab(t)}
            className={clsx(
              "border-b-2 px-4 py-2 text-[13px] font-medium transition-colors",
              leagueTab === t
                ? "border-[var(--accent)] text-[var(--accent-strong)]"
                : "border-transparent text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
          >
            {titleize(t)}
            {t === "submissions" && leagueSubmissions.length > 0 && (
              <span className="ml-1.5 text-[11px] text-[var(--fg-muted)]">
                {leagueSubmissions.length}
              </span>
            )}
          </button>
        ))}
      </div>

      {leagueTab === "overview" && (
        <div className="space-y-6">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5">
            <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
              <span className="w-36 shrink-0 text-[var(--fg-muted)]">Game</span>
              <span>{league.game.name}</span>
            </div>
            <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
              <span className="w-36 shrink-0 text-[var(--fg-muted)]">Mod</span>
              <span>{league.mod.name}</span>
            </div>
            <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
              <span className="w-36 shrink-0 text-[var(--fg-muted)]">
                Commissioner
              </span>
              <span>{league.commissioner_key}</span>
            </div>
            {league.description && (
              <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
                <span className="w-36 shrink-0 text-[var(--fg-muted)]">
                  Description
                </span>
                <span>{league.description}</span>
              </div>
            )}
            <div className="flex items-baseline gap-3 py-2 text-[13px]">
              <span className="w-36 shrink-0 text-[var(--fg-muted)]">
                Created
              </span>
              <span>{formatDate(league.created_at)}</span>
            </div>
          </div>
          <div>
            <SectionHeader>Divisions</SectionHeader>
            <Table>
              <TableHeader>
                <TH>Name</TH>
                <TH>Level</TH>
                <TH>Division Members</TH>
                <TH>Description</TH>
              </TableHeader>
              <TableBody>
                {leagueDivisions.length === 0 ? (
                  <EmptyTableRow message="No divisions" colSpan={4} />
                ) : (
                  leagueDivisions.map((div) => (
                    <TR
                      key={div.id}
                      className="cursor-pointer hover:bg-[var(--surface-alt)]"
                      onClick={() =>
                        setDetailView({ type: "division", id: div.id })
                      }
                    >
                      <TD className="font-medium text-[var(--accent-strong)]">
                        <IconLabel icon={ICONS.division}>{div.name}</IconLabel>
                      </TD>
                      <TD>{div.level}</TD>
                      <TD>
                        {
                          leaguePlacements.filter(
                            (p) => p.division.id === div.id,
                          ).length
                        }
                      </TD>
                      <TD className="text-[var(--fg-muted)]">
                        {div.description || "—"}
                      </TD>
                    </TR>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {leagueTab === "submissions" && (
        <div className="space-y-6">
          <SubmitPolicyForm
            leagueId={league.id}
            onDone={() => void refreshData()}
          />
          <div>
            <SectionHeader>
              Submissions ({leagueSubmissions.length})
            </SectionHeader>
            <Table>
              <TableHeader>
                <TH>Policy</TH>
                <TH>Player</TH>
                <TH>Status</TH>
                <TH>Division</TH>
                <TH>Date</TH>
              </TableHeader>
              <TableBody>
                {leagueSubmissions.length === 0 ? (
                  <EmptyTableRow message="No submissions yet" colSpan={5} />
                ) : (
                  leagueSubmissions.map((sub) => {
                    const entry = sub.league_policy_membership_id
                      ? allLeagueMemberships.find(
                          (p) => p.id === sub.league_policy_membership_id,
                        )
                      : undefined;
                    return (
                      <TR key={sub.id}>
                        <TD className="font-medium">
                          {sub.policy_version.label}
                        </TD>
                        <TD>
                          {sub.player ? (
                            <button
                              type="button"
                              className="font-medium text-[var(--accent-strong)] hover:underline"
                              onClick={() =>
                                setDetailView({
                                  type: "player",
                                  id: sub.player!.id,
                                })
                              }
                            >
                              {sub.player.name}
                            </button>
                          ) : (
                            <span className="text-[var(--fg-muted)]">—</span>
                          )}
                        </TD>
                        <TD>
                          <StatusTag status={sub.status} />
                        </TD>
                        <TD>
                          {entry ? (
                            <IconLabel icon={ICONS.division}>
                              {entry.division.name}
                            </IconLabel>
                          ) : (
                            <span className="text-[var(--fg-muted)]">—</span>
                          )}
                        </TD>
                        <TD className="text-[var(--fg-muted)]">
                          {formatDate(entry?.start_time ?? sub.created_at)}
                        </TD>
                      </TR>
                    );
                  })
                )}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {leagueTab === "standings" && (
        <div className="space-y-6">
          {leagueDivisions.map((div) => {
            const divPlacements = leaguePlacements.filter(
              (p) => p.division.id === div.id,
            );
            return (
              <div key={div.id}>
                <SectionHeader>
                  <IconLabel icon={ICONS.division}>{div.name}</IconLabel> (
                  {divPlacements.length})
                </SectionHeader>
                <Table>
                  <TableHeader>
                    <TH>#</TH>
                    <TH>Player</TH>
                    <TH>Policy</TH>
                    <TH>Placed</TH>
                  </TableHeader>
                  <TableBody>
                    {divPlacements.length === 0 ? (
                      <EmptyTableRow
                        message="No active division entries"
                        colSpan={4}
                      />
                    ) : (
                      divPlacements.map((p, i) => (
                        <TR key={p.id}>
                          <TD>{i + 1}</TD>
                          <TD className="font-medium">
                            {p.player ? (
                              <button
                                type="button"
                                className="text-[var(--accent-strong)] hover:underline"
                                onClick={() =>
                                  setDetailView({
                                    type: "player",
                                    id: p.player!.id,
                                  })
                                }
                              >
                                {p.player.name}
                              </button>
                            ) : (
                              <span className="text-[var(--fg-muted)]">—</span>
                            )}
                          </TD>
                          <TD>{p.policy_version.label}</TD>
                          <TD className="text-[var(--fg-muted)]">
                            {formatDate(p.start_time)}
                          </TD>
                        </TR>
                      ))
                    )}
                  </TableBody>
                </Table>
              </div>
            );
          })}
          {leagueDivisions.length === 0 && (
            <div className="text-sm text-[var(--fg-muted)]">
              No divisions configured
            </div>
          )}
        </div>
      )}
    </div>
  );
}
