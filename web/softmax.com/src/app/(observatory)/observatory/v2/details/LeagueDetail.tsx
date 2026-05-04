"use client";

import { useMemo, useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

import { DetailHeader } from "../components/DetailHeader";
import { DivisionTabs } from "../components/DivisionTabs";
import { UnifiedLeaderboard } from "../components/UnifiedLeaderboard";
import { SubmitPolicyForm } from "../components/SubmitPolicyForm";
import {
  EmptyTableRow,
  formatDate,
  ICONS,
  SectionHeader,
  StatusTag,
} from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function LeagueDetail({ leagueId }: { leagueId: string }) {
  const { data, refreshData, setDetailView, setActiveTab } = useV2Explorer();
  const [scrollToDivisionId, setScrollToDivisionId] = useState<string | null>(
    null,
  );

  const league = data.leagues.find((l) => l.id === leagueId);

  const leagueDivisions = useMemo(
    () =>
      league
        ? data.divisions
            .filter((d) => d.league.id === league.id)
            .sort((a, b) => a.level - b.level)
        : [],
    [data.divisions, league],
  );
  const leagueSubmissions = useMemo(
    () =>
      league ? data.submissions.filter((s) => s.league.id === league.id) : [],
    [data.submissions, league],
  );
  const allLeagueMemberships = useMemo(
    () =>
      league
        ? data.leaguePolicyMemberships.filter((p) => p.league.id === league.id)
        : [],
    [data.leaguePolicyMemberships, league],
  );
  const activeMemberCount = useMemo(
    () => allLeagueMemberships.filter((p) => p.is_active).length,
    [allLeagueMemberships],
  );

  if (!league) {
    return (
      <div className="py-16 text-center">
        <div className="text-[15px] text-[var(--fg-muted)]">
          League not found
        </div>
        <button
          type="button"
          onClick={() => setActiveTab("leagues")}
          className="mt-3 text-[13px] font-semibold text-[var(--accent-strong)] hover:underline"
        >
          Back to Leagues
        </button>
      </div>
    );
  }

  const subtitle =
    league.description ||
    `${leagueDivisions.length} division${leagueDivisions.length !== 1 ? "s" : ""} · ${activeMemberCount} active player${activeMemberCount !== 1 ? "s" : ""} · ${league.mod.name}`;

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
        subtitle={subtitle}
      />

      <div className="flex items-center gap-6 border-b border-[var(--border)] pb-4 text-[13px]">
        <span>
          <span className="text-[var(--fg-muted)]">Game</span>{" "}
          <button
            type="button"
            onClick={() => setDetailView({ type: "game", id: league.game.id })}
            className="font-semibold text-[var(--accent-strong)] hover:underline"
          >
            {league.game.name}
          </button>
        </span>
        <span>
          <span className="text-[var(--fg-muted)]">Mod</span>{" "}
          <button
            type="button"
            onClick={() => setDetailView({ type: "mod", id: league.mod.id })}
            className="font-semibold text-[var(--accent-strong)] hover:underline"
          >
            {league.mod.name}
          </button>
        </span>
        <span className="text-[var(--fg-muted)]">
          Created {formatDate(league.created_at)}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section>
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Standings
            </h2>
            <span className="text-[11.5px] text-[var(--fg-muted)]">
              {activeMemberCount > 0
                ? `${activeMemberCount} player${activeMemberCount !== 1 ? "s" : ""} enrolled`
                : null}
            </span>
          </div>
          {leagueDivisions.length === 0 ? (
            <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
              No divisions configured.
            </div>
          ) : (
            <>
              {leagueDivisions.length > 1 && (
                <DivisionTabs
                  divisions={leagueDivisions}
                  selectedId={scrollToDivisionId}
                  onSelect={setScrollToDivisionId}
                />
              )}
              <UnifiedLeaderboard
                divisions={leagueDivisions}
                scrollToDivisionId={scrollToDivisionId}
              />
              <div className="mt-4 flex flex-wrap gap-3 border-t border-[var(--border)] pt-3">
                {leagueDivisions.map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() =>
                      setDetailView({ type: "division", id: d.id })
                    }
                    className="text-[12px] font-semibold text-[var(--accent-strong)] hover:underline"
                  >
                    {d.name} Division &rarr;
                  </button>
                ))}
              </div>
            </>
          )}
        </section>

        <section className="border-l border-[var(--border)] pl-5">
          <SubmitPolicyForm
            leagueId={league.id}
            onDone={() => void refreshData()}
            title="Submit to League"
            variant="inline"
            instanceId={`league-detail-submit-${league.id}`}
          />
        </section>
      </div>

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
                    <TD className="font-medium">{sub.policy_version.label}</TD>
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
                        <button
                          type="button"
                          className="font-medium text-[var(--accent-strong)] hover:underline"
                          onClick={() =>
                            setDetailView({
                              type: "division",
                              id: entry.division.id,
                            })
                          }
                        >
                          {entry.division.name}
                        </button>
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
