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

import {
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

export function RoundsList() {
  const {
    data,
    refreshData,
    setDetailView,
    expandedRoundIds,
    setExpandedRoundIds,
  } = useV2Explorer();
  return (
    <div className="space-y-4">
      <CollapsibleSection label="Create Round">
        <CreateRoundForm data={data} onDone={() => void refreshData()} />
      </CollapsibleSection>
      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Rounds</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>Round</TH>
            <TH>League</TH>
            <TH>Division</TH>
            <TH>Backend</TH>
            <TH>Status</TH>
            <TH>Date</TH>
          </TableHeader>
          <TableBody>
            {data.rounds.length ? (
              data.rounds.map((round) => (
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
                    <TD>{round.division.league.name}</TD>
                    <TD>{round.division.name}</TD>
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
                      <TD colSpan={6}>
                        <RoundDetailInline roundId={round.id} />
                      </TD>
                    </TR>
                  )}
                </Fragment>
              ))
            ) : (
              <EmptyTableRow colSpan={7} message="No rounds yet." />
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
