import { Suspense } from "react";

import { createLoader, parseAsString } from "nuqs/server";

import { Card } from "@observatory/components/Card";
import { CopyableUri } from "@observatory/components/CopyableUri";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { LinkButton } from "@observatory/components/LinkButton";
import { Spinner } from "@observatory/components/Spinner";
import { StyledLink } from "@observatory/components/StyledLink";
import { UserDisplay } from "@observatory/components/UserDisplay";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import {
  matchesRoute,
  policiesRoute,
  policyVersionRoute,
  profileRoute,
} from "@observatory/lib/routes";
import {
  getPlayerStages,
  getSeasonStageContext,
  getStageLeaderboard,
} from "@observatory/lib/tournament/api";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";

import {
  PolicySeasonSelector,
  PolicyVersionSelector,
} from "../../policies/[policyId]/PolicyDetailSelectors";
import { SubmitPolicyToSeasonForm } from "../../policies/[policyId]/SubmitPolicyToSeasonForm";
import { PolicyVersionJobsCard } from "../../policies/versions/[policyVersionId]/PolicyVersionJobsCard";
import { PolicyVersionTournamentMembershipsCard } from "../../policies/versions/[policyVersionId]/PolicyVersionTournamentMembershipsCard";

const parseSearchParams = createLoader({
  versionId: parseAsString,
  season: parseAsString,
});

export default async function ExperimentalPolicyPage({
  params,
  searchParams: rawSearchParams,
}: {
  params: Promise<{ policyId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { policyId } = await params;
  const { versionId: requestedVersionId, season: requestedSeasonName } =
    await parseSearchParams(rawSearchParams);
  const repo = await getRepo();
  const [policyVersionsResponse, seasons] = await Promise.all([
    repo.getVersionsForPolicy(policyId, { limit: 200 }),
    repo.getSeasons(),
  ]);
  const policyVersions = [...policyVersionsResponse.entries].sort(
    (left, right) => right.version - left.version,
  );

  if (policyVersions.length === 0) {
    return (
      <StandardPageLayout>
        <div className="space-y-4">
          <div className="text-foreground text-2xl font-semibold">Policy</div>
          <div className="text-foreground-muted text-sm">
            No versions found for this policy.
          </div>
        </div>
      </StandardPageLayout>
    );
  }

  const selectedVersion =
    policyVersions.find((version) => version.id === requestedVersionId) ??
    policyVersions[0];
  const profileHref = profileRoute({ policyVersionId: selectedVersion.id });
  const versionDetailHref = policyVersionRoute(selectedVersion.id);
  const policyCreatedAt = policyVersions.at(-1)?.policy_created_at ?? null;
  const policyDisplay = formatPolicyVersion(
    selectedVersion,
    selectedVersion.id,
  );
  const memberships = await repo.getPolicyMemberships(selectedVersion.id);
  const membershipSeasonNames = Array.from(
    new Set(memberships.map((membership) => membership.season_name)),
  );
  const seasonOptions = membershipSeasonNames
    .map((seasonName) => {
      const season = seasons.find((candidate) => candidate.name === seasonName);
      return {
        value: seasonName,
        label: season?.display_name ?? seasonName,
      };
    })
    .sort((left, right) => left.label.localeCompare(right.label));
  const selectedSeasonName = membershipSeasonNames.includes(
    requestedSeasonName ?? "",
  )
    ? (requestedSeasonName ?? null)
    : (membershipSeasonNames[0] ?? null);
  const submissionSeasonOptions = seasons
    .map((season) => ({
      value: season.name,
      label: season.display_name,
    }))
    .sort((left, right) => left.label.localeCompare(right.label));

  const seasonDetail = selectedSeasonName
    ? await (async () => {
        const stageContext = await getSeasonStageContext(
          repo,
          selectedSeasonName,
        );
        const playerStages = getPlayerStages(
          stageContext.stages,
          stageContext.progress,
        );
        const stageRows = await Promise.all(
          playerStages.map(async (stage) => {
            const flowStage = stageContext.progress?.stage_flow.find(
              (entry) => entry.input_pool === stage.name,
            );
            const leaderboard = await getStageLeaderboard(
              repo,
              selectedSeasonName,
              stage.name,
              flowStage?.kind ?? null,
              stageContext.scorePoliciesPool,
            );

            if (leaderboard.kind === "policy") {
              const entry = leaderboard.rows.find(
                (row) => row.policy.id === selectedVersion.id,
              );
              return {
                label: flowStage?.description || stage.name,
                poolName: stage.name,
                rank: entry?.rank ?? null,
                score: entry?.score ?? null,
                matches: entry?.matches ?? null,
              };
            }

            if (leaderboard.kind === "score-policies") {
              const entry = leaderboard.rows.find(
                (row) => row.policy.id === selectedVersion.id,
              );
              return {
                label: flowStage?.description || stage.name,
                poolName: stage.name,
                rank: entry?.rank ?? null,
                score: entry?.placement_score ?? null,
                matches: entry?.team_appearances ?? null,
              };
            }

            return {
              label: flowStage?.description || stage.name,
              poolName: stage.name,
              rank: null,
              score: null,
              matches: null,
            };
          }),
        );

        return {
          mode: stageContext.teamSeason ? "tournament" : "freeplay",
          stageRows,
        };
      })()
    : null;

  return (
    <StandardPageLayout>
      <ServerDebugDrain />
      <div className="space-y-10">
        <div className="space-y-2">
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-2">
              <p className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
                Policy Version
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-foreground text-2xl font-semibold">
                  {policyDisplay}
                </h1>
                <div className="max-w-36 min-w-28">
                  <PolicyVersionSelector
                    versions={policyVersions.map((version) => ({
                      value: version.id,
                      label: `v${version.version}`,
                    }))}
                    selectedVersionId={selectedVersion.id}
                  />
                </div>
              </div>
              <div className="text-foreground-muted flex flex-wrap gap-3 text-sm">
                {policyCreatedAt && (
                  <span title={formatDate(policyCreatedAt)}>
                    Policy created: {formatRelativeTime(policyCreatedAt)}
                  </span>
                )}
                <span title={formatDate(selectedVersion.created_at)}>
                  Version created:{" "}
                  {formatRelativeTime(selectedVersion.created_at)}
                </span>
                <span>
                  User:{" "}
                  <UserDisplay
                    user={selectedVersion.user}
                    userId={selectedVersion.user_id}
                  />
                </span>
                <span className="flex items-center gap-1">
                  Policy ID:
                  <span className="text-foreground-subtle font-mono text-xs">
                    {policyId}
                  </span>
                </span>
                <span className="flex items-center gap-1">
                  Policy Version ID:
                  <span className="text-foreground-subtle font-mono text-xs">
                    {selectedVersion.id}
                  </span>
                </span>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <LinkButton href={profileHref} theme="secondary">
                View Profile
              </LinkButton>
              <LinkButton href={versionDetailHref} theme="secondary">
                Version Details
              </LinkButton>
              <LinkButton href={policiesRoute()} theme="tertiary">
                ← Back to policies
              </LinkButton>
            </div>
          </div>
          <CopyableUri
            uri={`metta://policy/${selectedVersion.name}:v${selectedVersion.version}`}
          />
        </div>

        <div className="space-y-5">
          <div className="space-y-1">
            <h2 className="text-foreground text-3xl font-bold">
              Season Performance
            </h2>
          </div>

          <div className="bg-surface border-border rounded-lg border p-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <PolicySeasonSelector
                seasons={seasonOptions}
                selectedSeasonName={selectedSeasonName}
              />
              <SubmitPolicyToSeasonForm
                policyId={policyId}
                policyVersionId={selectedVersion.id}
                seasons={submissionSeasonOptions}
                excludedSeasonNames={membershipSeasonNames}
                redirectHref={`/observatory/policies-experimental/${encodeURIComponent(policyId)}?versionId=${encodeURIComponent(selectedVersion.id)}`}
              />
            </div>
          </div>

          {selectedSeasonName ? (
            <Card>
              {seasonDetail && seasonDetail.stageRows.length > 0 ? (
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
                      {seasonDetail.stageRows.map((stage) => (
                        <tr
                          key={stage.poolName}
                          className="border-border border-b last:border-b-0"
                        >
                          <td className="py-3 pr-4">
                            <StyledLink
                              href={matchesRoute(selectedSeasonName, {
                                stage: stage.poolName,
                                policy_version_ids: [selectedVersion.id],
                                mode: seasonDetail.mode as
                                  | "freeplay"
                                  | "tournament",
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
                            {stage.score !== null
                              ? stage.score.toFixed(2)
                              : "—"}
                          </td>
                          <td className="text-foreground-muted py-3">
                            {stage.matches ?? "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="text-foreground-muted text-sm">
                  No stage data available yet.
                </div>
              )}
            </Card>
          ) : (
            <Card title="Season">
              <div className="bg-surface border-border flex flex-wrap items-end justify-between gap-3 rounded-lg border p-4">
                <div className="space-y-1">
                  <div className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
                    Season
                  </div>
                  <div className="text-foreground text-sm">
                    Not submitted to any season
                  </div>
                </div>
                <SubmitPolicyToSeasonForm
                  policyId={policyId}
                  policyVersionId={selectedVersion.id}
                  seasons={submissionSeasonOptions}
                  buttonLabel="Submit to a Season"
                  redirectHref={`/observatory/policies-experimental/${encodeURIComponent(policyId)}?versionId=${encodeURIComponent(selectedVersion.id)}`}
                />
              </div>
            </Card>
          )}
        </div>

        <Suspense fallback={<Spinner />}>
          <PolicyVersionJobsCard
            policyVersionId={selectedVersion.id}
            searchParams={rawSearchParams}
          />
        </Suspense>

        <Suspense fallback={<Spinner />}>
          <PolicyVersionTournamentMembershipsCard
            policyVersionId={selectedVersion.id}
          />
        </Suspense>
      </div>
    </StandardPageLayout>
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ policyId: string }>;
}) {
  const { policyId } = await params;
  const repo = await getRepo();
  const policyVersionsResponse = await repo.getVersionsForPolicy(policyId, {
    limit: 1,
  });
  const policyName = policyVersionsResponse.entries[0]?.name ?? "Policy";
  return {
    title: `${policyName} | Observatory`,
  };
}
