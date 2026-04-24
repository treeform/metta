"use client";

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
import { RoundsTable } from "../lists/RoundsList";
import {
  apiPatch,
  EmptyTableRow,
  formatDate,
  ICONS,
  IconLabel,
  SectionHeader,
} from "../shared";
import {
  CollapsibleSection,
  CreateRoundForm,
} from "../V2ExplorerRoundComponents";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionDetail({ divisionId }: { divisionId: string }) {
  const { data, refreshData, selectedPlayer, setDetailView } = useV2Explorer();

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
        <RoundsTable
          rounds={divRounds}
          onOpenRound={(round) =>
            setDetailView({ type: "round", id: round.id })
          }
          hideBackend
          emptyMessage="No rounds yet."
        />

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
                  const canSetChampion = selectedPlayer?.id === p.player?.id;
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
                      <TD>{p.policy_version.label}</TD>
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
