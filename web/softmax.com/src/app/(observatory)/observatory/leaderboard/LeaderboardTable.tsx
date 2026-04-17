"use client";

import { useState } from "react";

import { StyledLink } from "@observatory/components/StyledLink";
import { formatVoR } from "@observatory/utils/formatVoR";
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
      <Table theme="ink">
        <TableHeader>
          <TH className="w-16">Rank</TH>
          <TH>Policy</TH>
          <TH className="text-right">VoR</TH>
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
                    isMine ? "bg-ink-navy/5 dark:bg-ink-navy/10" : undefined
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
                        <span className="bg-ink-navy/10 text-ink-navy dark:bg-ink-navy/30 dark:text-ink-navy rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase">
                          You
                        </span>
                      )}
                    </div>
                  </TD>
                  <TD className="text-right font-mono">
                    {formatVoR(entry.score)}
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
