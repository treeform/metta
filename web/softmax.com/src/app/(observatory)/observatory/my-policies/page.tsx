import { Metadata } from "next";
import Link from "next/link";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { tournamentRoute } from "@observatory/lib/routes";
import { buildPolicyDetailHref } from "@observatory/utils/buildPolicyDetailHref";
import { formatPolicyVersion } from "@observatory/utils/format";

import { MyPoliciesTable } from "./MyPoliciesTable";
import { RecentUploads } from "./RecentUploads";
import { loadLatestPoliciesPage } from "./recentPolicies";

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

export default async function MyPoliciesPage() {
  const repo = await getRepo();
  const TOP_POLICIES_PER_SEASON = 50;
  const [recentPoliciesPage, seasons, myMemberships, seasonData] =
    await Promise.all([
      loadLatestPoliciesPage(repo),
      repo.getSeasons(),
      repo.getMyMemberships(),
      repo.getTopPerformingPoliciesBySeason({
        policy_limit: TOP_POLICIES_PER_SEASON,
      }),
    ]);

  // Fetch leaderboard counts per season for rank context.
  // N parallel calls (1 per season the user has policies in, typically 1-5).
  // These are parallelized via Promise.all; a bulk count endpoint would eliminate them.
  const uniqueSeasonNames = [...new Set(seasonData.map((s) => s.season_name))];
  const leaderboardCounts = new Map<string, number>();
  await Promise.all(
    uniqueSeasonNames.map(async (name) => {
      const lb = await repo.getSeasonLeaderboard(name);
      leaderboardCounts.set(name, lb.length);
    }),
  );

  // Flatten all policies across all seasons into one sorted list
  const allPolicies = seasonData.flatMap((s) =>
    s.policies.map((p) => ({
      ...p,
      seasonDisplayName: s.season_display_name,
      seasonRef: s.season_ref,
      seasonName: s.season_name,
      totalRanked: leaderboardCounts.get(s.season_name) ?? 0,
    })),
  );
  allPolicies.sort((a, b) => {
    // Rank ascending (best first), nulls last
    if (a.rank != null && b.rank != null) {
      if (a.rank !== b.rank) return a.rank - b.rank;
    } else if (a.rank != null) return -1;
    else if (b.rank != null) return 1;
    // Then by date descending
    return b.entered_at.localeCompare(a.entered_at);
  });

  // Active season names (in_progress)
  const activeSeasonNames = new Set(
    seasons.filter((s) => s.status === "in_progress").map((s) => s.name),
  );

  // Find the best-ranked policy for the editorial header
  const bestEntry = allPolicies.find((p) => p.rank != null);

  return (
    <StandardPageLayout>
      <ServerDebugDrain />

      <h1 className="text-foreground mb-6 font-serif text-[1.35rem] leading-[1.15] font-semibold md:text-[1.6rem]">
        {bestEntry ? (
          <>
            Your best policy is{" "}
            <Link
              href={buildPolicyDetailHref(bestEntry.policy_name, {
                version: bestEntry.policy_version,
              })}
              className="ink-link"
            >
              {formatMaybePolicyVersion({
                id: bestEntry.policy_version_id,
                name: bestEntry.policy_name,
                version: bestEntry.policy_version,
              })}
            </Link>
            , ranked #{bestEntry.rank}
            {bestEntry.totalRanked > 0 &&
              ` of ${bestEntry.totalRanked}`} in {bestEntry.seasonDisplayName}.
          </>
        ) : (
          <>
            You have{" "}
            {allPolicies.length > 0
              ? `${allPolicies.length} policies`
              : "no policies yet"}
            .
          </>
        )}
        {uniqueSeasonNames.length > 0 && (
          <>
            {" "}
            Competing in{" "}
            <Link href={tournamentRoute()} className="ink-link">
              {uniqueSeasonNames.length}{" "}
              {uniqueSeasonNames.length === 1 ? "tournament" : "tournaments"}
            </Link>
            .
          </>
        )}
      </h1>

      {/* Recent uploads — active policies sorted to top with indicator */}
      {recentPoliciesPage.entries.length > 0 && (
        <RecentUploads
          policies={recentPoliciesPage.entries}
          memberships={myMemberships}
          seasons={seasons}
          activeSeasonNames={[...activeSeasonNames]}
        />
      )}

      {/* Flat policies table */}
      {allPolicies.length > 0 ? (
        <Card title="Your policies">
          <MyPoliciesTable policies={allPolicies} />
        </Card>
      ) : (
        <Card title="Your policies">
          <div className="text-foreground-muted text-sm">
            You have not submitted any policies to a season yet.
          </div>
        </Card>
      )}
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "My Policies | Softmax Dashboard",
};
