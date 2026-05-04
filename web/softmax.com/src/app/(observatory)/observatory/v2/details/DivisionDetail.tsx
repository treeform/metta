"use client";

import { use, useEffect, useMemo, useState } from "react";

import type { RoundListPublic, RoundPublic } from "@observatory/lib/api";
import { AppContext } from "@observatory-app/AppContext";

import { DetailHeader } from "../components/DetailHeader";
import { DivisionLeaderboard } from "../components/DivisionLeaderboard";
import { Chip, StatusDot, toneForStatus } from "../components/primitives";
import { apiGet, apiPatch, formatDate, ICONS, SectionHeader } from "../shared";
import {
  CollapsibleSection,
  CreateRoundForm,
} from "../V2ExplorerRoundComponents";
import { useV2Explorer } from "../V2ExplorerContext";

const DIVISION_ROUNDS_PAGE_SIZE = 10;

export function DivisionDetail({ divisionId }: { divisionId: string }) {
  const { isSoftmaxTeamMember } = use(AppContext);
  const { data, refreshData, selectedPlayer, setDetailView, setActiveTab } =
    useV2Explorer();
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

  if (!division) {
    return (
      <div className="py-16 text-center">
        <div className="text-[15px] text-[var(--fg-muted)]">
          Division not found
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

  const subtitle =
    division.description ||
    `Level ${division.level} · ${divPlacements.length} active player${divPlacements.length !== 1 ? "s" : ""} · ${totalRounds} round${totalRounds !== 1 ? "s" : ""}`;

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: league?.game.name ?? "Game",
            icon: ICONS.game,
            onClick: league
              ? () => setDetailView({ type: "game", id: league.game.id })
              : undefined,
          },
          {
            label: league?.name ?? "League",
            icon: ICONS.league,
            onClick: league
              ? () => setDetailView({ type: "league", id: league.id })
              : undefined,
          },
          { label: division.name, icon: ICONS.division },
        ]}
        title={division.name}
        subtitle={subtitle}
      />

      {commissionerDescription && (
        <div className="flex flex-wrap gap-6 border-b border-[var(--border)] pb-4 text-[13px] text-[var(--text-muted)]">
          {commissionerDescription.round_schedule && (
            <span>
              <span className="text-[var(--fg-muted)]">Schedule</span>{" "}
              {commissionerDescription.round_schedule}
            </span>
          )}
          {commissionerDescription.leaderboard_rules && (
            <span>
              <span className="text-[var(--fg-muted)]">Scoring</span>{" "}
              {commissionerDescription.leaderboard_rules}
            </span>
          )}
          {commissionerDescription.next_round && (
            <span>
              <span className="text-[var(--fg-muted)]">Next</span>{" "}
              {commissionerDescription.next_round}
            </span>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section>
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Leaderboard
            </h2>
            <span className="text-[11.5px] text-[var(--fg-muted)]">
              {divPlacements.length} active player
              {divPlacements.length !== 1 ? "s" : ""}
            </span>
          </div>
          <DivisionLeaderboard divisionId={division.id} />

          {divPlacements.length > 0 && (
            <div className="mt-5 border-t border-[var(--border)] pt-4">
              <SectionHeader>
                Division Members ({divPlacements.length})
              </SectionHeader>
              <div>
                {divPlacements.map((p, i) => {
                  const canSetChampion =
                    isSoftmaxTeamMember && selectedPlayer?.id === p.player?.id;
                  return (
                    <div
                      key={p.id}
                      className="flex items-baseline gap-3.5 border-b border-[rgba(0,0,0,0.06)] py-[5px] text-[13px]"
                    >
                      <span className="w-6 shrink-0 text-right text-[var(--fg-muted)] tabular-nums">
                        {i + 1}
                      </span>
                      <span className="min-w-0 flex-1 truncate">
                        {p.player ? (
                          <button
                            type="button"
                            className="font-semibold text-[var(--accent-strong)] hover:underline"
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
                      </span>
                      <span className="shrink-0 text-[12px] text-[var(--fg-muted)]">
                        {p.policy_version.label}
                      </span>
                      {canSetChampion ? (
                        <button
                          type="button"
                          className="champion-badge"
                          onClick={() => {
                            void apiPatch(
                              `/v2/league-policy-memberships/${p.id}`,
                              { is_champion: !p.is_champion },
                            ).then(() => refreshData());
                          }}
                        >
                          {p.is_champion ? "Champion" : "Set Champion"}
                        </button>
                      ) : p.is_champion ? (
                        <span className="champion-badge">Champion</span>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </section>

        <section className="border-l border-[var(--border)] pl-5">
          <div className="mb-3 flex items-end justify-between gap-3">
            <h2 className="text-[18px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Rounds
            </h2>
            <span className="text-[11.5px] text-[var(--fg-muted)]">
              {totalRounds} total
            </span>
          </div>

          {isSoftmaxTeamMember && (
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
          )}

          {roundsLoading ? (
            <div className="py-4 text-[12px] text-[var(--fg-muted)] italic">
              Loading rounds...
            </div>
          ) : divRounds.length === 0 ? (
            <div className="py-8 text-center text-[13px] text-[var(--text-muted)] italic">
              No rounds yet.
            </div>
          ) : (
            <div>
              {divRounds.map((r: RoundPublic) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => setDetailView({ type: "round", id: r.id })}
                  className="group flex w-full items-center justify-between gap-3 border-b border-[rgba(0,0,0,0.06)] py-2 text-left transition-colors"
                >
                  <div className="min-w-0">
                    <span className="text-[15px] font-[var(--font-serif)] text-[var(--ink)]">
                      Round #{r.round_number}
                    </span>
                    <div className="mt-0.5 text-[11px] text-[var(--fg-muted)]">
                      {r.completed_at
                        ? formatDate(r.completed_at)
                        : r.started_at
                          ? `Started ${formatDate(r.started_at)}`
                          : formatDate(r.created_at)}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Chip tone={toneForStatus(r.status)}>
                      <StatusDot status={r.status} /> {r.status}
                    </Chip>
                    <span className="text-[11px] text-[var(--fg-muted)] opacity-0 group-hover:opacity-100">
                      &rarr;
                    </span>
                  </div>
                </button>
              ))}

              {totalRoundPages > 1 && (
                <div className="mt-3 flex items-center justify-between text-[11px] text-[var(--fg-muted)]">
                  <button
                    type="button"
                    className="font-semibold disabled:opacity-40"
                    onClick={() =>
                      setRoundPage((page) => Math.max(0, page - 1))
                    }
                    disabled={roundPage === 0}
                  >
                    &larr; Prev
                  </button>
                  <span>
                    {roundPage + 1} / {totalRoundPages}
                  </span>
                  <button
                    type="button"
                    className="font-semibold disabled:opacity-40"
                    onClick={() =>
                      setRoundPage((page) =>
                        Math.min(totalRoundPages - 1, page + 1),
                      )
                    }
                    disabled={roundPage >= totalRoundPages - 1}
                  >
                    Next &rarr;
                  </button>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
