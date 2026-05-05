"use client";

import { use, useEffect, useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { RoundListPublic } from "@observatory/lib/api";
import { AppContext } from "@observatory-app/AppContext";

import { DetailHeader } from "../components/DetailHeader";
import { DivisionLeaderboard } from "../components/DivisionLeaderboard";
import { RoundsTable } from "../lists/RoundsList";
import {
  apiPatch,
  apiGet,
  EmptyTableRow,
  formatDate,
  SectionHeader,
} from "../shared";
import {
  CollapsibleSection,
  CreateRoundForm,
} from "../V2ExplorerRoundComponents";
import { useV2Explorer } from "../V2ExplorerContext";

const DIVISION_ROUNDS_PAGE_SIZE = 10;

export function DivisionDetail({ divisionId }: { divisionId: string }) {
  const { isSoftmaxTeamMember } = use(AppContext);
  const { data, refreshData, selectedPlayer, setDetailView } = useV2Explorer();
  const [roundPage, setRoundPage] = useState(0);
  const [roundsPage, setRoundsPage] = useState<RoundListPublic | null>(null);
  const [roundsLoading, setRoundsLoading] = useState(true);
  const [roundsRefreshKey, setRoundsRefreshKey] = useState(0);

  const division = data.divisions.find((d) => d.id === divisionId);
  const league = division
    ? data.leagues.find((l) => l.id === division.league.id)
    : undefined;

  useEffect(() => {
    setRoundPage(0);
  }, [divisionId]);

  useEffect(() => {
    if (!division) return;
    let cancelled = false;
    setRoundsLoading(true);
    void apiGet<RoundListPublic>(
      `/v2/rounds?division_id=${division.id}&limit=${DIVISION_ROUNDS_PAGE_SIZE}&offset=${roundPage * DIVISION_ROUNDS_PAGE_SIZE}`,
    ).then((page) => {
      if (cancelled) return;
      setRoundsPage(page);
      setRoundsLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [division, roundPage, roundsRefreshKey]);

  if (!division)
    return <div className="text-[var(--fg-muted)]">Division not found</div>;

  const divPlacements = data.leaguePolicyMemberships.filter(
    (p) => p.division.id === division.id && p.is_active,
  );
  const divRounds = roundsPage?.entries ?? [];
  const totalRounds = roundsPage?.total_count ?? 0;
  const totalRoundPages = Math.max(
    1,
    Math.ceil(totalRounds / DIVISION_ROUNDS_PAGE_SIZE),
  );
  const commissionerDescription = division.commissioner_description;
  const reloadRounds = () => setRoundsRefreshKey((key) => key + 1);

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: league?.game.name ?? "Game",
            onClick: league
              ? () => setDetailView({ type: "game", id: league.game.id })
              : undefined,
          },
          {
            label: league?.name ?? "League",
            onClick: league
              ? () => setDetailView({ type: "league", id: league.id })
              : undefined,
          },
          { label: division.name },
        ]}
        title={division.name}
        subtitle={
          <>
            Level {division.level}
            {division.description && ` · ${division.description}`}
          </>
        }
      />

      <div className="space-y-6">
        {commissionerDescription ? (
          <div className="grid gap-4 md:grid-cols-2">
            <section className="rounded border border-[var(--border)] px-4 py-3">
              <SectionHeader>Round Schedule</SectionHeader>
              <div className="mt-2 space-y-2 text-[13px] text-[var(--text-muted)]">
                <p>{commissionerDescription.round_schedule}</p>
                {commissionerDescription.next_round ? (
                  <p>{commissionerDescription.next_round}</p>
                ) : null}
                <p>{commissionerDescription.round_structure}</p>
              </div>
            </section>
            <section className="rounded border border-[var(--border)] px-4 py-3">
              <SectionHeader>Leaderboard Rules</SectionHeader>
              <p className="mt-2 text-[13px] text-[var(--text-muted)]">
                {commissionerDescription.leaderboard_rules}
              </p>
            </section>
          </div>
        ) : null}

        <DivisionLeaderboard divisionId={division.id} />

        {isSoftmaxTeamMember ? (
          <CollapsibleSection label="Create Round">
            <CreateRoundForm
              data={data}
              leagueId={division.league.id}
              divisionId={division.id}
              onDone={() => {
                setRoundPage(0);
                reloadRounds();
                void refreshData();
              }}
            />
          </CollapsibleSection>
        ) : null}
        <RoundsTable
          rounds={divRounds}
          onOpenRound={(round) =>
            setDetailView({ type: "round", id: round.id })
          }
          hideBackend
          emptyMessage={roundsLoading ? "Loading rounds..." : "No rounds yet."}
        />
        <div className="flex items-center justify-between">
          <SectionHeader>Rounds ({totalRounds})</SectionHeader>
          <div className="flex items-center gap-2 text-[11px] text-[var(--fg-muted)]">
            <button
              type="button"
              className="rounded-[3px] border border-[var(--border)] px-2 py-1 disabled:opacity-40"
              onClick={() => setRoundPage((page) => Math.max(0, page - 1))}
              disabled={roundPage === 0 || roundsLoading}
            >
              Prev
            </button>
            <span>
              Page {roundPage + 1} of {totalRoundPages}
            </span>
            <button
              type="button"
              className="rounded-[3px] border border-[var(--border)] px-2 py-1 disabled:opacity-40"
              onClick={() =>
                setRoundPage((page) => Math.min(totalRoundPages - 1, page + 1))
              }
              disabled={roundPage >= totalRoundPages - 1 || roundsLoading}
            >
              Next
            </button>
          </div>
        </div>

        <div>
          <SectionHeader>
            Division Members ({divPlacements.length})
          </SectionHeader>
          <Table>
            <TableHeader>
              <TH>#</TH>
              <TH>Player</TH>
              <TH>Policy</TH>
              <TH>Champion</TH>
              <TH>Placed</TH>
            </TableHeader>
            <TableBody>
              {divPlacements.length === 0 ? (
                <EmptyTableRow
                  message="No active division entries"
                  colSpan={5}
                />
              ) : (
                divPlacements.map((p, i) => {
                  const canSetChampion =
                    isSoftmaxTeamMember && selectedPlayer?.id === p.player?.id;
                  return (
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
                      <TD>
                        <a
                          href={`/observatory/policies/versions/${p.policy_version.id}`}
                          className="font-medium text-[var(--accent-strong)] hover:underline"
                        >
                          {p.policy_version.label}
                        </a>
                      </TD>
                      <TD>
                        {canSetChampion ? (
                          <button
                            type="button"
                            className={`rounded-full px-2 py-0.5 text-[10px] font-[var(--font-sans)] font-semibold tracking-[0.08em] uppercase transition-colors duration-100 ${
                              p.is_champion
                                ? "bg-[var(--amber-soft)] text-[var(--exclusive)]"
                                : "bg-[var(--surface-alt)] text-[var(--fg-muted)] hover:bg-[var(--amber-soft)] hover:text-[var(--exclusive)]"
                            }`}
                            onClick={() => {
                              void apiPatch(
                                `/v2/league-policy-memberships/${p.id}`,
                                {
                                  is_champion: !p.is_champion,
                                },
                              ).then(() => refreshData());
                            }}
                          >
                            {p.is_champion ? "Champion" : "Set Champion"}
                          </button>
                        ) : (
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-[var(--font-sans)] font-semibold tracking-[0.08em] uppercase ${
                              p.is_champion
                                ? "bg-[var(--amber-soft)] text-[var(--exclusive)]"
                                : "bg-[var(--surface-alt)] text-[var(--fg-muted)]"
                            }`}
                          >
                            {p.is_champion ? "Champion" : "—"}
                          </span>
                        )}
                      </TD>
                      <TD className="text-[var(--fg-muted)]">
                        {formatDate(p.start_time)}
                      </TD>
                    </TR>
                  );
                })
              )}
            </TableBody>
          </Table>
        </div>
      </div>
    </div>
  );
}
