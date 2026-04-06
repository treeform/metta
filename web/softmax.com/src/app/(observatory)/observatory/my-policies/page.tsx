import { Metadata } from "next";
import type { CSSProperties } from "react";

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

const TOP_POLICIES_GRID_TEMPLATE =
  "minmax(0,2fr) minmax(88px,120px) minmax(88px,120px) minmax(120px,160px)";
const topPoliciesGridStyle: CSSProperties = {
  gridTemplateColumns: TOP_POLICIES_GRID_TEMPLATE,
};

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
              <div
                className="text-foreground-muted hidden gap-4 border-b py-2 text-left font-medium md:grid"
                style={topPoliciesGridStyle}
              >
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
                        <summary className="cursor-pointer list-none py-3">
                          <div className="flex min-w-0 items-center gap-3 md:hidden">
                            <span className="text-foreground-muted text-xs transition-transform group-open:rotate-90">
                              ▶
                            </span>
                            <div className="min-w-0 flex-1">
                              <div className="text-foreground truncate font-medium">
                                {season_display_name}
                              </div>
                              {!canonical ? (
                                <div className="text-foreground-muted mt-0.5 text-xs">
                                  v{season_version}
                                </div>
                              ) : null}
                            </div>
                          </div>
                          <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 md:hidden">
                            <div>
                              <dt className="text-foreground-muted text-xs tracking-[0.04em] uppercase">
                                Best rank
                              </dt>
                              <dd className="text-foreground mt-1 font-medium">
                                {best_rank ?? "—"}
                              </dd>
                            </div>
                            <div>
                              <dt className="text-foreground-muted text-xs tracking-[0.04em] uppercase">
                                Policies
                              </dt>
                              <dd className="text-foreground mt-1 font-medium">
                                {total_policy_count}
                              </dd>
                            </div>
                            <div className="col-span-2">
                              <dt className="text-foreground-muted text-xs tracking-[0.04em] uppercase">
                                Latest submission
                              </dt>
                              <dd
                                className="text-foreground mt-1 font-medium"
                                title={
                                  latest_submission
                                    ? formatDate(latest_submission)
                                    : undefined
                                }
                              >
                                {latest_submission
                                  ? formatRelativeTime(latest_submission)
                                  : "—"}
                              </dd>
                            </div>
                          </dl>
                          <div
                            className="hidden items-center gap-4 md:grid"
                            style={topPoliciesGridStyle}
                          >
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
                          </div>
                        </summary>

                        <div className="bg-surface-alt border-border mb-3 overflow-hidden rounded-lg border">
                          {policies.length === 0 ? (
                            <div className="text-foreground-muted p-4 text-sm">
                              No ranked or submitted policies found for this
                              season.
                            </div>
                          ) : (
                            <div className="space-y-3">
                              {total_policy_count > policies.length ? (
                                <div className="text-foreground-muted px-4 pt-4 text-sm">
                                  Showing {policies.length} of{" "}
                                  {total_policy_count} submitted policies.
                                </div>
                              ) : null}
                              <div
                                className="text-foreground-muted hidden gap-4 border-b px-4 py-2 text-left font-medium md:grid"
                                style={topPoliciesGridStyle}
                              >
                                <div>Policy</div>
                                <div>Rank</div>
                                <div>Score</div>
                                <div>Submitted</div>
                              </div>
                              <div className="hidden md:block">
                                {policies.map((policy) => (
                                  <div
                                    key={`${season_ref}-${policy.policy_version_id}`}
                                    className="border-border grid gap-4 border-b px-4 py-3 last:border-b-0"
                                    style={topPoliciesGridStyle}
                                  >
                                    <div className="min-w-0 pr-4">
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
                                    </div>
                                    <div className="text-foreground-muted">
                                      {policy.rank ?? "—"}
                                    </div>
                                    <div className="text-foreground-muted">
                                      {policy.score !== null
                                        ? policy.score.toFixed(1)
                                        : "—"}
                                    </div>
                                    <div
                                      className="text-foreground-muted"
                                      title={formatDate(policy.entered_at)}
                                    >
                                      {formatRelativeTime(policy.entered_at)}
                                    </div>
                                  </div>
                                ))}
                              </div>
                              <div className="space-y-3 px-4 pb-4 md:hidden">
                                {policies.map((policy) => (
                                  <div
                                    key={`${season_ref}-${policy.policy_version_id}`}
                                    className="bg-surface rounded-lg border border-white/60 p-3 shadow-sm dark:border-gray-800"
                                  >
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
                                    <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3">
                                      <div>
                                        <dt className="text-foreground-muted text-xs tracking-[0.04em] uppercase">
                                          Rank
                                        </dt>
                                        <dd className="text-foreground mt-1 font-medium">
                                          {policy.rank ?? "—"}
                                        </dd>
                                      </div>
                                      <div>
                                        <dt className="text-foreground-muted text-xs tracking-[0.04em] uppercase">
                                          Score
                                        </dt>
                                        <dd className="text-foreground mt-1 font-medium">
                                          {policy.score !== null
                                            ? policy.score.toFixed(1)
                                            : "—"}
                                        </dd>
                                      </div>
                                      <div className="col-span-2">
                                        <dt className="text-foreground-muted text-xs tracking-[0.04em] uppercase">
                                          Submitted
                                        </dt>
                                        <dd
                                          className="text-foreground mt-1 font-medium"
                                          title={formatDate(policy.entered_at)}
                                        >
                                          {formatRelativeTime(
                                            policy.entered_at,
                                          )}
                                        </dd>
                                      </div>
                                    </dl>
                                  </div>
                                ))}
                              </div>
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
