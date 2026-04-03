"use client";

import { useMemo, useState } from "react";

import { Card } from "@observatory/components/Card";
import { StyledLink } from "@observatory/components/StyledLink";
import { matchesRoute } from "@observatory/lib/routes";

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
  }[];
} | null;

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
                    {stage.rank ?? "—"}
                  </td>
                  <td className="text-foreground-muted py-3 pr-4">
                    {stage.score !== null ? stage.score.toFixed(2) : "—"}
                  </td>
                  <td className="text-foreground-muted py-3">
                    {stage.matches ?? "—"}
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
