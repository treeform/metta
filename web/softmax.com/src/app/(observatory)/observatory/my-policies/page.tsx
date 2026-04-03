import { Metadata } from "next";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { StyledLink } from "@observatory/components/StyledLink";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { myPoliciesRoute, policyRoute } from "@observatory/lib/routes";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";

import { RecentPoliciesTable } from "./RecentPoliciesTable";
import { loadLatestPoliciesPage } from "./recentPolicies";

function buildPolicyDetailHref(
  policyName: string | null | undefined,
  params: { version?: number | null },
) {
  return policyName
    ? policyRoute({
        policyName,
        version: params.version,
      })
    : myPoliciesRoute();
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
  const TOP_POLICIES_PER_SEASON = 10;
  const [recentPoliciesPage, seasons, myMemberships, seasonData] =
    await Promise.all([
      loadLatestPoliciesPage(repo),
      repo.getSeasons(),
      repo.getMyMemberships(),
      repo.getTopPerformingPoliciesBySeason({
        policy_limit: TOP_POLICIES_PER_SEASON,
      }),
    ]);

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
            <div className="space-y-0.5 text-sm">
              <div className="text-foreground-muted grid grid-cols-[minmax(0,2fr)_120px_120px_160px] gap-4 border-b py-2 text-left font-medium">
                <div>Season</div>
                <div>Best rank</div>
                <div>Policies</div>
                <div>Latest submission</div>
              </div>
              <div className="space-y-0">
                {seasonData.map(
                  ({
                    season_ref,
                    season_display_name,
                    season_version,
                    canonical,
                    policies,
                    best_rank,
                    latest_submission,
                    total_policy_count,
                  }) => {
                    return (
                      <details
                        key={season_ref}
                        id={seasonSectionId(season_ref)}
                        className="group border-border border-b last:border-b-0"
                      >
                        <summary className="grid cursor-pointer list-none grid-cols-[minmax(0,2fr)_120px_120px_160px] items-center gap-4 py-3">
                          <div className="flex min-w-0 items-center gap-3">
                            <span className="text-foreground-muted text-xs transition-transform group-open:rotate-90">
                              ▶
                            </span>
                            <span className="text-foreground truncate font-medium">
                              {season_display_name}
                            </span>
                            {!canonical ? (
                              <span className="text-foreground-muted shrink-0 text-xs">
                                v{season_version}
                              </span>
                            ) : null}
                          </div>
                          <span className="text-foreground-muted">
                            {best_rank ?? "—"}
                          </span>
                          <span className="text-foreground-muted">
                            {total_policy_count}
                          </span>
                          <span
                            className="text-foreground-muted"
                            title={
                              latest_submission
                                ? formatDate(latest_submission)
                                : undefined
                            }
                          >
                            {latest_submission
                              ? formatRelativeTime(latest_submission)
                              : "—"}
                          </span>
                        </summary>

                        <div className="bg-surface-alt border-border mb-3 rounded-lg border p-4">
                          {policies.length === 0 ? (
                            <div className="text-foreground-muted text-sm">
                              No ranked or submitted policies found for this
                              season.
                            </div>
                          ) : (
                            <div className="space-y-3">
                              {total_policy_count > policies.length ? (
                                <div className="text-foreground-muted text-sm">
                                  Showing {policies.length} of{" "}
                                  {total_policy_count} submitted policies.
                                </div>
                              ) : null}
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
                                  {policies.map((policy) => (
                                    <tr
                                      key={`${season_ref}-${policy.policy_version_id}`}
                                      className="border-border border-b last:border-b-0"
                                    >
                                      <td className="py-3 pr-4">
                                        <StyledLink
                                          href={buildPolicyDetailHref(
                                            policy.policy_name,
                                            {
                                              version: policy.policy_version,
                                            },
                                          )}
                                          className="font-medium"
                                        >
                                          {formatMaybePolicyVersion({
                                            id: policy.policy_version_id,
                                            name: policy.policy_name,
                                            version: policy.policy_version,
                                          })}
                                        </StyledLink>
                                      </td>
                                      <td className="text-foreground-muted py-3 pr-4">
                                        {policy.rank ?? "—"}
                                      </td>
                                      <td className="text-foreground-muted py-3 pr-4">
                                        {policy.score !== null
                                          ? policy.score.toFixed(1)
                                          : "—"}
                                      </td>
                                      <td
                                        className="text-foreground-muted py-3"
                                        title={formatDate(policy.entered_at)}
                                      >
                                        {formatRelativeTime(policy.entered_at)}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      </details>
                    );
                  },
                )}
              </div>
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
            seasons={seasons}
          />
        )}
      </Card>
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "My Policies | Softmax Dashboard",
};
