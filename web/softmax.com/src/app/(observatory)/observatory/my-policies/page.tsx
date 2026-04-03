import { Metadata } from "next";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { StyledLink } from "@observatory/components/StyledLink";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import {
  myPoliciesRoute,
  policyExperimentalRoute,
} from "@observatory/lib/routes";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";

import { RecentPoliciesTable } from "./RecentPoliciesTable";
import { loadLatestPoliciesPage } from "./recentPolicies";
import {
  selectLatestSubmittedSeasonVersions,
  shouldShowSeasonVersionTag,
} from "./seasonSelection";

function buildPolicyDetailHref(
  policyId: string | null | undefined,
  params: { versionId?: string | null; season?: string | null },
) {
  const searchParams = new URLSearchParams();
  if (params.versionId) searchParams.set("versionId", params.versionId);
  if (params.season) searchParams.set("season", params.season);
  const query = searchParams.toString();
  const base = policyId ? policyExperimentalRoute(policyId) : myPoliciesRoute();
  return query ? `${base}?${query}` : base;
}

function formatMaybePolicyVersion(policy: {
  id: string;
  name: string | null;
  version: number | null;
}) {
  return policy.name && policy.version !== null
    ? formatPolicyVersion(
        { name: policy.name, version: policy.version },
        policy.id,
      )
    : policy.id;
}

function seasonSectionId(seasonName: string) {
  return `season-${seasonName.replace(/[^a-zA-Z0-9_-]+/g, "-")}`;
}

export default async function MyPoliciesPage() {
  const repo = await getRepo();
  const [recentPoliciesPage, seasons, myMemberships, myMembershipsDetailed] =
    await Promise.all([
      loadLatestPoliciesPage(repo),
      repo.getSeasons(),
      repo.getMyMemberships(),
      repo.getMyMembershipsDetailed(),
    ]);
  const selectedSeasons = selectLatestSubmittedSeasonVersions(
    myMembershipsDetailed,
    seasons,
  );

  const seasonData = await Promise.all(
    selectedSeasons.map(async (season) => {
      const [policies, leaderboard] = await Promise.all([
        repo.getSeasonPolicies(season.seasonRef, { mine: true }),
        repo.getSeasonLeaderboard(season.seasonRef),
      ]);
      const leaderboardByPolicyVersionId = new Map(
        leaderboard.map((entry) => [entry.policy.id, entry]),
      );
      const rows = [...policies].sort((left, right) => {
        const leftRank = leaderboardByPolicyVersionId.get(left.policy.id)?.rank;
        const rightRank = leaderboardByPolicyVersionId.get(
          right.policy.id,
        )?.rank;
        if (
          leftRank !== undefined &&
          rightRank !== undefined &&
          leftRank !== rightRank
        ) {
          return leftRank - rightRank;
        }
        if (leftRank !== undefined) return -1;
        if (rightRank !== undefined) return 1;
        return right.entered_at.localeCompare(left.entered_at);
      });

      return {
        season,
        rows,
        leaderboardByPolicyVersionId,
        bestRank: rows
          .map((row) => leaderboardByPolicyVersionId.get(row.policy.id)?.rank)
          .find((rank) => rank !== undefined),
        latestSubmission:
          rows.length > 0
            ? rows.reduce(
                (latest, row) =>
                  row.entered_at > latest ? row.entered_at : latest,
                rows[0].entered_at,
              )
            : null,
      };
    }),
  );
  const seasonPolicyVersionIds = [
    ...new Set(
      seasonData.flatMap(({ rows }) => rows.map((row) => row.policy.id)),
    ),
  ];
  const seasonPolicyVersions =
    seasonPolicyVersionIds.length > 0
      ? await repo.getPolicyVersionsBatch(seasonPolicyVersionIds)
      : [];
  const seasonPolicyByVersionId = new Map(
    seasonPolicyVersions.map((version) => [version.id, version]),
  );

  return (
    <StandardPageLayout>
      <ServerDebugDrain />
      <Card title="Top performing policies">
        {seasonData.length === 0 ? (
          <div className="text-foreground-muted text-sm">
            You have not submitted any policies to a season yet.
          </div>
        ) : (
          <div className="space-y-5">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="border-border border-b text-left">
                    <th className="text-foreground-muted px-0 py-2 font-medium">
                      Season
                    </th>
                    <th className="text-foreground-muted px-0 py-2 font-medium">
                      Best rank
                    </th>
                    <th className="text-foreground-muted px-0 py-2 font-medium">
                      Policies
                    </th>
                    <th className="text-foreground-muted px-0 py-2 font-medium">
                      Latest submission
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {seasonData.map(
                    ({
                      season,
                      rows,
                      leaderboardByPolicyVersionId,
                      bestRank,
                      latestSubmission,
                    }) => {
                      return (
                        <tr
                          key={season.seasonRef}
                          className="border-border border-b last:border-b-0"
                        >
                          <td colSpan={4} className="px-0 py-0">
                            <details
                              id={seasonSectionId(season.seasonRef)}
                              className="group"
                            >
                              <summary className="grid cursor-pointer list-none grid-cols-[minmax(0,2fr)_120px_120px_160px] items-center gap-4 px-0 py-3">
                                <div className="flex items-center gap-3">
                                  <span className="text-foreground-muted text-xs transition-transform group-open:rotate-90">
                                    ▶
                                  </span>
                                  <span className="text-foreground font-medium">
                                    {season.displayName}
                                  </span>
                                  {shouldShowSeasonVersionTag(season) ? (
                                    <span className="text-foreground-muted text-xs">
                                      v{season.selectedVersion}
                                    </span>
                                  ) : null}
                                </div>
                                <span className="text-foreground-muted">
                                  {bestRank ?? "—"}
                                </span>
                                <span className="text-foreground-muted">
                                  {rows.length}
                                </span>
                                <span
                                  className="text-foreground-muted"
                                  title={
                                    latestSubmission
                                      ? formatDate(latestSubmission)
                                      : undefined
                                  }
                                >
                                  {latestSubmission
                                    ? formatRelativeTime(latestSubmission)
                                    : "—"}
                                </span>
                              </summary>

                              <div className="bg-surface-alt border-border mb-3 rounded-lg border p-4">
                                {rows.length === 0 ? (
                                  <div className="text-foreground-muted text-sm">
                                    No submitted policies found for this season.
                                  </div>
                                ) : (
                                  <table className="w-full border-collapse text-sm">
                                    <thead>
                                      <tr className="border-border border-b text-left">
                                        <th className="text-foreground-muted px-0 py-2 font-medium">
                                          Policy
                                        </th>
                                        <th className="text-foreground-muted px-0 py-2 font-medium">
                                          Rank
                                        </th>
                                        <th className="text-foreground-muted px-0 py-2 font-medium">
                                          Score
                                        </th>
                                        <th className="text-foreground-muted px-0 py-2 font-medium">
                                          Submitted
                                        </th>
                                      </tr>
                                    </thead>
                                    <tbody>
                                      {rows.map((row) => {
                                        const leaderboardEntry =
                                          leaderboardByPolicyVersionId.get(
                                            row.policy.id,
                                          );
                                        const policyVersion =
                                          seasonPolicyByVersionId.get(
                                            row.policy.id,
                                          );
                                        return (
                                          <tr
                                            key={`${season.seasonRef}-${row.policy.id}`}
                                            className="border-border border-b last:border-b-0"
                                          >
                                            <td className="py-3 pr-4">
                                              <StyledLink
                                                href={buildPolicyDetailHref(
                                                  policyVersion?.policy_id,
                                                  {
                                                    versionId: row.policy.id,
                                                    season: season.seasonRef,
                                                  },
                                                )}
                                                className="font-medium"
                                              >
                                                {formatMaybePolicyVersion(
                                                  row.policy,
                                                )}
                                              </StyledLink>
                                            </td>
                                            <td className="text-foreground-muted py-3 pr-4">
                                              {leaderboardEntry?.rank ?? "—"}
                                            </td>
                                            <td className="text-foreground-muted py-3 pr-4">
                                              {leaderboardEntry
                                                ? leaderboardEntry.score.toFixed(
                                                    1,
                                                  )
                                                : "—"}
                                            </td>
                                            <td
                                              className="text-foreground-muted py-3"
                                              title={formatDate(row.entered_at)}
                                            >
                                              {formatRelativeTime(
                                                row.entered_at,
                                              )}
                                            </td>
                                          </tr>
                                        );
                                      })}
                                    </tbody>
                                  </table>
                                )}
                              </div>
                            </details>
                          </td>
                        </tr>
                      );
                    },
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      <Card title="Recently uploaded policies">
        {recentPoliciesPage.entries.length === 0 ? (
          <div className="text-foreground-muted text-sm">
            You have not uploaded any policies yet.
          </div>
        ) : (
          <RecentPoliciesTable
            initialPolicies={recentPoliciesPage.entries}
            initialOffset={recentPoliciesPage.nextOffset}
            initialHasMoreRemote={recentPoliciesPage.hasMoreRemote}
            memberships={myMemberships}
          />
        )}
      </Card>
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "My Policies | Softmax Dashboard",
};
