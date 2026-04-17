"use client";

import { useMemo, useState } from "react";

import { Card } from "@observatory/components/Card";
import { StyledLink } from "@observatory/components/StyledLink";
import { matchesRoute } from "@observatory/lib/routes";

import { formatVoR } from "@observatory/utils/formatVoR";

import { PolicySeasonSelector } from "./[policyId]/PolicyDetailSelectors";
import { SubmitPolicyToSeasonForm } from "./[policyId]/SubmitPolicyToSeasonForm";

type SeasonOption = {
  value: string;
  label: string;
};

type PolicySeasonPerformanceDetail = {
  mode: "freeplay" | "tournament";
  stageRows: {
    label: string;
    poolName: string;
    rank: number | null;
    score: number | null;
    matches: number | null;
    totalRanked: number;
    medianMatches: number;
  }[];
} | null;

function matchCountChip(
  matches: number,
  medianMatches: number,
): { label: string; color: string } | null {
  if (medianMatches <= 0) return null;
  const ratio = matches / medianMatches;
  if (ratio < 0.5) return { label: "low-n", color: "var(--ink-terracotta)" };
  if (ratio <= 1.5) return null; // typical — no chip needed
  if (ratio <= 2.5) return { label: "high-n", color: "var(--ink-sage)" };
  return { label: "grinder", color: "var(--ink-sage)" };
}

export function PolicySeasonPerformanceCard({
  policyVersionId,
  initialSelectedSeasonName,
  initialAccessibleSeasonNames,
  initialSeasonOptions,
  submissionSeasonOptions,
  seasonDetails,
  canSubmit,
}: {
  policyVersionId: string;
  initialSelectedSeasonName: string | null;
  initialAccessibleSeasonNames: string[];
  initialSeasonOptions: SeasonOption[];
  submissionSeasonOptions: SeasonOption[];
  seasonDetails: Record<string, PolicySeasonPerformanceDetail>;
  canSubmit: boolean;
}) {
  const [selectedSeasonName, setSelectedSeasonName] = useState(
    initialSelectedSeasonName,
  );
  const [accessibleSeasonNames, setAccessibleSeasonNames] = useState(
    initialAccessibleSeasonNames,
  );
  const [seasonOptions, setSeasonOptions] = useState(initialSeasonOptions);

  const selectedSeasonDetail = selectedSeasonName
    ? (seasonDetails[selectedSeasonName] ?? null)
    : null;
  const sortedSeasonOptions = useMemo(
    () =>
      [...seasonOptions].sort((left, right) =>
        left.label.localeCompare(right.label),
      ),
    [seasonOptions],
  );

  return (
    <Card title="Season Performance">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <PolicySeasonSelector
          seasons={sortedSeasonOptions}
          selectedSeasonName={selectedSeasonName}
          onSeasonChange={setSelectedSeasonName}
        />
        {canSubmit ? (
          <SubmitPolicyToSeasonForm
            policyVersionId={policyVersionId}
            seasons={submissionSeasonOptions}
            excludedSeasonNames={accessibleSeasonNames}
            onSubmitted={(seasonName) => {
              const submittedSeason = submissionSeasonOptions.find(
                (season) => season.value === seasonName,
              );
              if (submittedSeason) {
                setSeasonOptions((current) =>
                  current.some((season) => season.value === seasonName)
                    ? current
                    : [...current, submittedSeason],
                );
              }
              setAccessibleSeasonNames((current) =>
                current.includes(seasonName)
                  ? current
                  : [...current, seasonName],
              );
              setSelectedSeasonName(seasonName);
            }}
          />
        ) : null}
      </div>
      {!selectedSeasonName ? (
        <div className="text-foreground-muted text-sm">
          Not in any accessible season yet.
        </div>
      ) : !selectedSeasonDetail ||
        selectedSeasonDetail.stageRows.length === 0 ? (
        <div className="text-foreground-muted text-sm">
          No stage data available yet.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-border border-b text-left">
                <th className="text-foreground-muted px-0 py-2 font-medium">
                  Stage
                </th>
                <th className="text-foreground-muted px-0 py-2 font-medium">
                  Rank
                </th>
                <th className="text-foreground-muted px-0 py-2 font-medium">
                  Score
                </th>
                <th className="text-foreground-muted px-0 py-2 font-medium">
                  Matches
                </th>
              </tr>
            </thead>
            <tbody>
              {selectedSeasonDetail.stageRows.map((stage) => (
                <tr
                  key={stage.poolName}
                  className="border-border border-b last:border-b-0"
                >
                  <td className="py-3 pr-4">
                    <StyledLink
                      href={matchesRoute(selectedSeasonName, {
                        stage: stage.poolName,
                        policy_version_ids: [policyVersionId],
                        mode: selectedSeasonDetail.mode,
                      })}
                      className="font-medium"
                    >
                      {stage.label}
                    </StyledLink>
                  </td>
                  <td className="text-foreground-muted py-3 pr-4">
                    {stage.rank != null ? (
                      <span>
                        #{stage.rank}
                        {stage.totalRanked > 0 && (
                          <span className="text-foreground-muted">
                            /{stage.totalRanked}
                          </span>
                        )}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="text-foreground-muted py-3 pr-4">
                    {stage.score !== null ? (
                      <span>
                        {formatVoR(stage.score)}
                        {stage.rank != null && stage.totalRanked > 1 && (
                          <span className="ml-1 text-xs opacity-60">
                            P
                            {100 -
                              Math.ceil((stage.rank / stage.totalRanked) * 100)}
                          </span>
                        )}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="text-foreground-muted py-3">
                    {stage.matches != null ? (
                      <span className="inline-flex items-center gap-1.5">
                        {stage.matches}
                        {(() => {
                          const chip = matchCountChip(
                            stage.matches,
                            stage.medianMatches,
                          );
                          if (!chip) return null;
                          return (
                            <span
                              className="rounded-full px-1.5 py-0.5 text-[10px] leading-none font-medium"
                              style={{
                                color: chip.color,
                                backgroundColor: `color-mix(in srgb, ${chip.color} 10%, transparent)`,
                              }}
                            >
                              {chip.label}
                            </span>
                          );
                        })()}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
