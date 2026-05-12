"use client";

import { useEffect, useMemo, useState } from "react";

import type {
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
} from "@observatory/lib/api";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

import { DetailHeader } from "../components/DetailHeader";
import { Eyebrow } from "../components/primitives";
import { SubmitPolicyForm } from "../components/SubmitPolicyForm";
import {
  apiGet,
  EmptyTableRow,
  formatDate,
  ICONS,
  IconLabel,
  SectionHeader,
  StatusTag,
} from "../shared";
import { canonicalCoworldIdForGame } from "../canonicalCoworld";
import { useV2Explorer } from "../V2ExplorerContext";

function useLeagueData(leagueId: string, refreshKey: number) {
  const [submissions, setSubmissions] = useState<LeagueSubmissionPublic[]>([]);
  const [memberships, setMemberships] = useState<
    LeaguePolicyMembershipPublic[]
  >([]);

  useEffect(() => {
    let cancelled = false;

    Promise.all([
      apiGet<LeagueSubmissionPublic[]>(
        `/v2/league-submissions?league_id=${leagueId}&limit=200`,
      ),
      apiGet<LeaguePolicyMembershipPublic[]>(
        `/v2/league-policy-memberships?league_id=${leagueId}&limit=200`,
      ),
    ]).then(([sub, mem]) => {
      if (cancelled) return;
      setSubmissions(sub);
      setMemberships(mem);
    });

    return () => {
      cancelled = true;
    };
  }, [leagueId, refreshKey]);

  return { submissions, memberships };
}

export function LeagueDetail({ leagueId }: { leagueId: string }) {
  const { data, refreshData, setActiveTab, setDetailView } = useV2Explorer();
  const [leagueRefreshKey, setLeagueRefreshKey] = useState(0);
  const { submissions: leagueSubmissions, memberships: allLeagueMemberships } =
    useLeagueData(leagueId, leagueRefreshKey);

  const league = data.leagues.find((l) => l.id === leagueId);
  if (!league)
    return <div className="text-[var(--fg-muted)]">League not found</div>;

  const leagueDivisions = data.divisions
    .filter((d) => d.league.id === league.id)
    .sort((a, b) => a.level - b.level);
  const leaguePlacements = useMemo(
    () => allLeagueMemberships.filter((p) => p.is_active),
    [allLeagueMemberships],
  );
  const refreshLeagueData = () => {
    setLeagueRefreshKey((key) => key + 1);
    void refreshData();
  };
  const leagueSourceName = league.game.coworld_name ?? "Coworld";
  const coworldId = canonicalCoworldIdForGame(data, league.game);

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: "League Play",
            onClick: () => {
              setDetailView(null);
              setActiveTab("leagues");
            },
          },
          {
            label: league.game.name,
            onClick: () => setDetailView({ type: "game", id: league.game.id }),
          },
          { label: league.name },
        ]}
        title={league.name}
        subtitle={leagueSourceName}
        right={
          coworldId ? (
            <button
              type="button"
              onClick={() => setDetailView({ type: "coworld", id: coworldId })}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1.5 text-[12px] font-semibold text-[var(--fg-muted)] hover:text-[var(--accent-strong)]"
            >
              View coworld →
            </button>
          ) : null
        }
      />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section className="card p-5">
          <div className="mb-4">
            <Eyebrow>League</Eyebrow>
            <h2 className="mt-1 text-[20px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Details
            </h2>
            {league.description ? (
              <p className="mt-2 max-w-[720px] text-[13px] text-[var(--text-muted)] italic">
                {league.description}
              </p>
            ) : null}
          </div>
          <div className="grid gap-x-8 gap-y-4 border-t border-[var(--border)] pt-4 sm:grid-cols-2">
            <div>
              <div className="eyebrow text-[var(--fg-muted)]">Game</div>
              <button
                type="button"
                onClick={() =>
                  setDetailView({ type: "game", id: league.game.id })
                }
                className="mt-1 text-left text-[14px] font-semibold text-[var(--accent-strong)] hover:underline"
              >
                {league.game.name}
              </button>
            </div>
            <div>
              <div className="eyebrow text-[var(--fg-muted)]">Coworld</div>
              {coworldId ? (
                <button
                  type="button"
                  onClick={() =>
                    setDetailView({ type: "coworld", id: coworldId })
                  }
                  className="mt-1 text-left text-[14px] font-semibold text-[var(--accent-strong)] hover:underline"
                >
                  {leagueSourceName}
                </button>
              ) : (
                <div className="mt-1 text-[14px] font-semibold text-[var(--ink)]">
                  {leagueSourceName}
                </div>
              )}
            </div>
            <div>
              <div className="eyebrow text-[var(--fg-muted)]">Created</div>
              <div className="mt-1 text-[13px] text-[var(--fg-muted)]">
                {formatDate(league.created_at)}
              </div>
            </div>
          </div>
        </section>

        <section className="card p-5">
          <SubmitPolicyForm
            leagueId={league.id}
            onDone={refreshLeagueData}
            title="Submit policy"
            variant="inline"
            instanceId={`league-detail-submit-${league.id}`}
          />
        </section>
      </div>

      <section className="card p-5">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <Eyebrow tone="accent">Standings</Eyebrow>
            <h2 className="mt-1 text-[22px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Division ladders
            </h2>
            <p className="mt-1 max-w-[680px] text-[13px] text-[var(--text-muted)] italic">
              Current division leaders and recent ladder movement for this
              league.
            </p>
          </div>
          <span className="text-[11.5px] text-[var(--fg-muted)]">
            {leaguePlacements.length} active{" "}
            {leaguePlacements.length === 1 ? "entry" : "entries"}
          </span>
        </div>
        {leagueDivisions.length === 0 ? (
          <div className="rounded-[4px] border border-dashed border-[var(--border)] px-4 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
            No divisions configured.
          </div>
        ) : (
          <div className="flex flex-wrap gap-4">
            {leagueDivisions.map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => setDetailView({ type: "division", id: d.id })}
                className="group flex items-baseline gap-2 border-b-2 border-[var(--border)] px-1 py-2 text-left transition-colors hover:border-[var(--accent-strong)]"
              >
                <span className="text-[14px] font-[var(--font-serif)] font-semibold text-[var(--ink)] group-hover:text-[var(--accent-strong)]">
                  {d.name}
                </span>
                <span className="text-[11px] text-[var(--fg-muted)]">
                  Level {d.level}
                  {d.description ? ` · ${d.description}` : ""}
                </span>
                <span className="ml-6 shrink-0 text-[12px] text-[var(--fg-muted)] transition-colors group-hover:text-[var(--accent-strong)]">
                  &rarr;
                </span>
              </button>
            ))}
          </div>
        )}
      </section>

      <section>
        <SectionHeader>Submissions ({leagueSubmissions.length})</SectionHeader>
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
                      <a
                        href={`/observatory/policies/versions/${sub.policy_version.id}`}
                        className="text-[var(--accent-strong)] hover:underline"
                      >
                        {sub.policy_version.label}
                      </a>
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
      </section>
    </div>
  );
}
