import { ActionableInsight } from "@observatory/components/ActionableInsight";
import { Last24HoursCard } from "@observatory/components/Last24HoursCard";
import { LineagesTable } from "@observatory/components/LineagesTable";
import { QuickStatsBar } from "@observatory/components/QuickStatsBar";
import { VoRGrowthChart } from "@observatory/components/VoRGrowthChart";
import { deriveInsight } from "@observatory/lib/insights";
import type {
  FreeplayResultEntry,
  LeaderboardEntry,
  MyDashboardResponse,
  RecentMatchSummary,
  SeasonMatchSummary,
  VoRTimeSeriesResponse,
} from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";

/** Convert SeasonMatchSummary[] (multi-player) to per-user RecentMatchSummary[] */
function toRecentMatches(
  matches: SeasonMatchSummary[],
  userPolicyNames: Set<string>,
): RecentMatchSummary[] {
  return matches.flatMap((m) => {
    const userPlayer = m.players.find(
      (p) => p.policy.name != null && userPolicyNames.has(p.policy.name),
    );
    if (!userPlayer) return [];
    return [
      {
        match_id: m.id,
        season_name: m.season_name,
        pool_name: m.pool_name,
        status: m.status,
        policy_version_id: userPlayer.policy.id,
        policy_name: userPlayer.policy.name ?? "",
        policy_version: userPlayer.policy.version ?? 0,
        score: userPlayer.score,
        opponent_count: m.players.length - 1,
        completed_at: m.created_at,
        created_at: m.created_at,
      },
    ];
  });
}

/** Compute community stats from leaderboard for chart reference lines */
function computeCommunityStats(leaderboard: LeaderboardEntry[]) {
  if (leaderboard.length === 0) return null;
  const scores = leaderboard.map((e) => e.score).sort((a, b) => a - b);
  const median = scores[Math.floor(scores.length / 2)];
  const top10Idx = Math.floor(scores.length * 0.9);
  const top10Pct = scores[Math.min(top10Idx, scores.length - 1)];
  return { median, top10Pct };
}

export async function MyDashboardContent({
  dashboard: dashboardProp,
  leaderboard = [],
  enrichedMatches = [],
  freeplayResults,
  liveSeasonNames,
  latestPolicyName,
  heroBestVersion,
  vorTimeSeries,
}: {
  dashboard?: MyDashboardResponse;
  leaderboard?: LeaderboardEntry[];
  enrichedMatches?: SeasonMatchSummary[];
  freeplayResults?: FreeplayResultEntry[];
  liveSeasonNames?: Set<string>;
  latestPolicyName?: string;
  /** Backend-authoritative best version for the hero policy (from home summary). */
  heroBestVersion?: { policyName: string; version: number } | null;
  vorTimeSeries?: VoRTimeSeriesResponse | null;
} = {}) {
  const dashboard = dashboardProp ?? (await (await getRepo()).getMyDashboard());
  const communityStats = computeCommunityStats(leaderboard);

  const userPolicyNames = new Set(dashboard.policies.map((p) => p.policy_name));
  const recentMatches =
    enrichedMatches.length > 0
      ? toRecentMatches(enrichedMatches, userPolicyNames)
      : dashboard.recent_matches;

  let insight = deriveInsight({
    policies: dashboard.policies,
    enrichedMatches,
    freeplayResults,
  });

  const currentVersionRank = (() => {
    if (dashboard.policies.length === 0 || leaderboard.length === 0)
      return null;
    const latest = latestPolicyName
      ? dashboard.policies.find((p) => p.policy_name === latestPolicyName)
      : null;
    const effective =
      latest ??
      dashboard.policies.reduce((best, p) =>
        p.latest_version > best.latest_version ? p : best,
      );
    const entry = leaderboard.find(
      (e) =>
        e.policy.name === effective.policy_name &&
        e.policy.version === effective.latest_version,
    );
    return entry ? { rank: entry.rank, total: leaderboard.length } : null;
  })();

  return (
    <>
      <QuickStatsBar
        dashboard={dashboard}
        currentVersionRank={currentVersionRank}
        recentMatches={recentMatches}
        liveSeasonNames={liveSeasonNames}
      />
      <ActionableInsight insight={insight} />
      <VoRGrowthChart
        allMatches={enrichedMatches}
        vorTimeSeries={vorTimeSeries}
        userPolicyNames={userPolicyNames}
        communityStats={communityStats}
        leaderboard={leaderboard}
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <LineagesTable
          policies={dashboard.policies}
          enrichedMatches={recentMatches}
          allMatches={enrichedMatches}
          freeplayResults={freeplayResults}
          currentVersionRank={currentVersionRank}
          liveSeasonNames={liveSeasonNames}
          heroBestVersion={heroBestVersion}
        />
        <Last24HoursCard matches={recentMatches} allMatches={enrichedMatches} />
      </div>
    </>
  );
}
