"use client";

import { useState } from "react";

import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

type LeaderboardTableEntry = {
  displayRank: number;
  matches: number;
  policyId: string;
  policyLabel: string;
  score: number;
};

export function LeaderboardTable({
  collapsedSize,
  entries,
  initialShowAll,
  matchHrefByPolicyId,
  policyHrefByPolicyId,
  submittedPolicyIds,
}: {
  collapsedSize: number;
  entries: LeaderboardTableEntry[];
  initialShowAll: boolean;
  matchHrefByPolicyId: Record<string, string>;
  policyHrefByPolicyId: Record<string, string>;
  submittedPolicyIds: string[];
}) {
  const [showAll, setShowAll] = useState(initialShowAll);
  const visibleEntries = showAll ? entries : entries.slice(0, collapsedSize);
  const submittedPolicyIdSet = new Set(submittedPolicyIds);

  return (
    <>
      <Table>
        <TableHeader>
          <TH className="w-16">Rank</TH>
          <TH>Policy</TH>
          <TH className="text-right">Score</TH>
          <TH className="text-right">Matches</TH>
        </TableHeader>
        <TableBody>
          {entries.length === 0 ? (
            <TR>
              <TD
                colSpan={4}
                className="text-foreground-muted py-6 text-center"
              >
                No leaderboard entries yet.
              </TD>
            </TR>
          ) : (
            visibleEntries.map((entry) => {
              const isMine = submittedPolicyIdSet.has(entry.policyId);
              return (
                <TR
                  key={entry.policyId}
                  className={
                    isMine ? "bg-blue-50/70 dark:bg-blue-950/20" : undefined
                  }
                >
                  <TD className="font-medium">{entry.displayRank}</TD>
                  <TD>
                    <div className="flex items-center gap-2">
                      <StyledLink
                        href={policyHrefByPolicyId[entry.policyId]}
                        className="font-medium"
                      >
                        {entry.policyLabel}
                      </StyledLink>
                      {isMine && (
                        <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-blue-700 uppercase dark:bg-blue-950/50 dark:text-blue-300">
                          You
                        </span>
                      )}
                    </div>
                  </TD>
                  <TD className="text-right font-mono">
                    {entry.score.toPrecision(4)}
                  </TD>
                  <TD className="text-right">
                    <StyledLink
                      href={matchHrefByPolicyId[entry.policyId]}
                      theme="muted"
                    >
                      {entry.matches}
                    </StyledLink>
                  </TD>
                </TR>
              );
            })
          )}
        </TableBody>
      </Table>
      {entries.length > collapsedSize ? (
        <div className="pt-4">
          <button
            type="button"
            onClick={() => setShowAll((value) => !value)}
            className="text-foreground-muted hover:text-foreground cursor-pointer text-sm font-medium"
          >
            {showAll ? "Show less" : "Show more"}
          </button>
        </div>
      ) : null}
    </>
  );
}
