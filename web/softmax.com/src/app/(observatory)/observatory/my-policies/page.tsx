import { Metadata } from "next";
import Link from "next/link";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import type { FreeplayResultEntry } from "@observatory/lib/api";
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
  const TOP_POLICIES_PER_SEASON = 100;
  const [recentPoliciesPage, seasons, myMemberships, seasonData] =
    await Promise.all([
      loadLatestPoliciesPage(repo),
      repo.getSeasons(),
      repo.getMyMemberships(),
      repo.getTopPerformingPoliciesBySeason({
        policy_limit: TOP_POLICIES_PER_SEASON,
      }),
    ]);

  const activeSeasonList = seasons.filter((s) => s.status === "in_progress");

  // Fetch leaderboard counts + freeplay data in parallel
  const uniqueSeasonNames = [...new Set(seasonData.map((s) => s.season_name))];
  const leaderboardCounts = new Map<string, number>();
  // [leaderboard void, freeplayArrays] — leaderboard populates the Map as a side-effect
  const [, freeplayArrays] = await Promise.all([
    Promise.all(
      uniqueSeasonNames.map(async (name) => {
        const lb = await repo.getSeasonLeaderboard(name);
        leaderboardCounts.set(name, lb.length);
      }),
    ),
    Promise.all(
      activeSeasonList.map((s) =>
        repo
          .getFreeplayResults(s.name)
          .catch(() => [] as FreeplayResultEntry[]),
      ),
    ),
  ]);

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
  const activeSeasonNames = new Set(activeSeasonList.map((s) => s.name));

  // Build ranking lookup for active policies: policy_version_id → rankings per season
  const activeRankings: Record<
    string,
    {
      rank: number | null;
      score: number | null;
      totalRanked: number;
      seasonDisplayName: string;
    }[]
  > = {};
  for (const p of allPolicies) {
    if (!activeSeasonNames.has(p.seasonName)) continue;
    (activeRankings[p.policy_version_id] ??= []).push({
      rank: p.rank,
      score: p.score,
      totalRanked: p.totalRanked,
      seasonDisplayName: p.seasonDisplayName,
    });
  }

  // Build lookup: policy_version_id → freeplay details per season
  const freeplayByVersion: Record<
    string,
    {
      seasonName: string;
      seasonDisplayName: string;
      mode: "freeplay" | "tournament";
      matches: number;
      matchesRemaining: number;
      pool: string;
      retired: boolean;
    }[]
  > = {};
  for (let i = 0; i < activeSeasonList.length; i++) {
    const season = activeSeasonList[i];
    const mode =
      season.tournament_type === "freeplay" ? "freeplay" : "tournament";
    for (const r of freeplayArrays[i]) {
      const vid = r.leaderboard.policy.id;
      (freeplayByVersion[vid] ??= []).push({
        seasonName: season.name,
        seasonDisplayName: season.display_name,
        mode,
        matches: r.leaderboard.matches,
        matchesRemaining: r.freeplay.matches_remaining,
        pool: r.freeplay.pool,
        retired: r.freeplay.retired,
      });
    }
  }

  // Find the best-ranked policy for the editorial header
  const bestEntry = allPolicies.find((p) => p.rank != null);

  return (
    <StandardPageLayout>
      <ServerDebugDrain />

      <div className="border-border mb-6 space-y-4 border-b pb-6">
        <h1 className="text-foreground font-serif text-[1.65rem] leading-[1.15] font-semibold md:text-[2.1rem]">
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
                ` of ${bestEntry.totalRanked}`} in {bestEntry.seasonDisplayName}
              .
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

        {/* Recent uploads — compact scrollable list */}
        {recentPoliciesPage.entries.length > 0 && (
          <RecentUploads
            policies={recentPoliciesPage.entries}
            memberships={myMemberships}
            seasons={seasons}
            activeSeasonNames={[...activeSeasonNames]}
            activeRankings={activeRankings}
            freeplayByVersion={freeplayByVersion}
          />
        )}
      </div>

      {/* Flat policies table */}
      {allPolicies.length > 0 ? (
        <Card title="Your policies">
          <MyPoliciesTable policies={allPolicies} />
        </Card>
      ) : (
        <Card title="Your policies">
          <div className="text-foreground-muted text-sm">
            You have not submitted any policies to a season yet.{" "}
            <Link href={tournamentRoute()} className="ink-link">
              Submit your first policy
            </Link>
          </div>
        </Card>
      )}
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "My Policies | Softmax Dashboard",
};
