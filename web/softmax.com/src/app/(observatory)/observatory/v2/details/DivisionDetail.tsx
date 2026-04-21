"use client";

import { Fragment } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

import { DetailHeader } from "../components/DetailHeader";
import { DivisionLeaderboard } from "../components/DivisionLeaderboard";
import {
  apiPatch,
  EmptyTableRow,
  formatDate,
  ICONS,
  IconLabel,
  SectionHeader,
  StatusTag,
  toggleSetItem,
} from "../shared";
import {
  CollapsibleSection,
  CreateRoundForm,
  RoundDetailInline,
} from "../V2ExplorerRoundComponents";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionDetail({ divisionId }: { divisionId: string }) {
  const {
    data,
    refreshData,
    setDetailView,
    expandedRoundIds,
    setExpandedRoundIds,
  } = useV2Explorer();

  const division = data.divisions.find((d) => d.id === divisionId);
  if (!division)
    return <div className="text-[var(--fg-muted)]">Division not found</div>;

  const league = data.leagues.find((l) => l.id === division.league.id);
  const divPlacements = data.leaguePolicyMemberships.filter(
    (p) => p.division.id === division.id && p.is_active,
  );
  const divRounds = data.rounds.filter((r) => r.division.id === division.id);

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
        subtitle={
          <>
            Level {division.level}
            {division.description && ` · ${division.description}`}
          </>
        }
      />

      <div className="space-y-6">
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
                    <TD>
                      <button
                        className={`rounded-full px-2 py-0.5 text-[10px] font-[var(--font-sans)] font-semibold tracking-[0.08em] uppercase transition-colors duration-100 ${
                          p.is_champion
                            ? "bg-[rgba(143,91,63,0.14)] text-[#8f5b3f]"
                            : "bg-[var(--surface-alt)] text-[var(--fg-muted)] hover:bg-[rgba(143,91,63,0.1)] hover:text-[#8f5b3f]"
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
                    </TD>
                    <TD className="text-[var(--fg-muted)]">
                      {formatDate(p.start_time)}
                    </TD>
                  </TR>
                ))
              )}
            </TableBody>
          </Table>
        </div>

        <DivisionLeaderboard divisionId={division.id} />

        <div className="flex items-center justify-between">
          <SectionHeader>Rounds ({divRounds.length})</SectionHeader>
        </div>
        <CollapsibleSection label="Create Round">
          <CreateRoundForm
            data={data}
            leagueId={division.league.id}
            divisionId={division.id}
            onDone={() => void refreshData()}
          />
        </CollapsibleSection>
        <div>
          <Table>
            <TableHeader>
              <TH>Round</TH>
              <TH>Backend</TH>
              <TH>Status</TH>
              <TH>Date</TH>
            </TableHeader>
            <TableBody>
              {divRounds.length === 0 ? (
                <EmptyTableRow message="No rounds yet" colSpan={4} />
              ) : (
                divRounds.map((round) => (
                  <Fragment key={round.id}>
                    <TR
                      className="cursor-pointer hover:bg-[var(--surface-alt)]"
                      onClick={() =>
                        setExpandedRoundIds((prev) =>
                          toggleSetItem(prev, round.id),
                        )
                      }
                    >
                      <TD>
                        <div className="flex items-center gap-2">
                          <span className="text-[11px] text-[var(--fg-muted)]">
                            {expandedRoundIds.has(round.id) ? "▼" : "▶"}
                          </span>
                          <IconLabel icon={ICONS.round}>
                            #{round.round_number}
                          </IconLabel>
                          <button
                            type="button"
                            className="ml-1 rounded bg-[var(--accent-strong)] px-2 py-0.5 text-[10px] font-medium text-white hover:brightness-110"
                            onClick={(e) => {
                              e.stopPropagation();
                              setDetailView({ type: "round", id: round.id });
                            }}
                          >
                            View
                          </button>
                        </div>
                      </TD>
                      <TD>
                        <StatusTag status={round.execution_backend} />
                      </TD>
                      <TD>
                        <StatusTag status={round.status} />
                      </TD>
                      <TD className="text-[var(--fg-muted)]">
                        {formatDate(round.created_at)}
                      </TD>
                    </TR>
                    {expandedRoundIds.has(round.id) && (
                      <TR key={`${round.id}-detail`}>
                        <TD colSpan={4}>
                          <RoundDetailInline roundId={round.id} />
                        </TD>
                      </TR>
                    )}
                  </Fragment>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </div>
    </div>
  );
}
