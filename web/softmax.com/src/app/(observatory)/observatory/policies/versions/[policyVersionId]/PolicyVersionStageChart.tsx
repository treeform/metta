import { getRepo } from "@observatory/lib/repo/server";
import { stageLabel } from "@observatory/lib/tournament/stages";
import { formatPolicyVersion } from "@observatory/utils/format";

import {
  PlayersStageScoreChart,
  type PolicyStageSeries,
} from "@observatory-app/tournament/[seasonName]/players/PlayersStageScoreChart";

export async function PolicyVersionStageChart({
  policyVersionId,
}: {
  policyVersionId: string;
}) {
  const repo = await getRepo();
  const rankings = await repo.getPolicyRankings(policyVersionId);
  if (rankings.length === 0) return null;

  // Group rankings by season and pick the season with the most pools.
  const poolsBySeason = new Map<string, string[]>();
  for (const r of rankings) {
    const pools = poolsBySeason.get(r.season_name);
    if (pools) {
      pools.push(r.pool_name);
    } else {
      poolsBySeason.set(r.season_name, [r.pool_name]);
    }
  }

  let primarySeason = "";
  let maxPools = 0;
  for (const [season, pools] of poolsBySeason) {
    if (pools.length > maxPools) {
      maxPools = pools.length;
      primarySeason = season;
    }
  }

  const poolNames = poolsBySeason.get(primarySeason)!;

  // Fetch leaderboard data for each pool in parallel.
  const leaderboards = await Promise.all(
    poolNames.map(async (poolName) => {
      const entries = await repo.getSeasonStageLeaderboard(
        primarySeason,
        "policy",
        poolName,
      );
      return { poolName, entries };
    }),
  );

  // Build stages.
  const stages = poolNames.map((poolName) => ({
    key: poolName,
    label: stageLabel(poolName),
    selected: false,
  }));

  // Collect all unique policies across every pool.
  const policyMap = new Map<
    string,
    { name: string | null; version: number | null }
  >();
  for (const { entries } of leaderboards) {
    for (const entry of entries) {
      if (!policyMap.has(entry.policy.id)) {
        policyMap.set(entry.policy.id, {
          name: entry.policy.name,
          version: entry.policy.version,
        });
      }
    }
  }

  // Index leaderboard entries by pool -> policyId for fast lookup.
  const entryByPoolPolicy = new Map<
    string,
    Map<string, (typeof leaderboards)[number]["entries"][number]>
  >();
  for (const { poolName, entries } of leaderboards) {
    const byPolicy = new Map<string, (typeof entries)[number]>();
    for (const entry of entries) {
      byPolicy.set(entry.policy.id, entry);
    }
    entryByPoolPolicy.set(poolName, byPolicy);
  }

  // Build one series per policy.
  const series: PolicyStageSeries[] = Array.from(policyMap.entries()).map(
    ([policyId, info]) => ({
      policyId,
      policyLabel: formatPolicyVersion(
        info.name && info.version != null
          ? { name: info.name, version: info.version }
          : null,
        policyId,
      ),
      points: poolNames.map((poolName) => {
        const entry = entryByPoolPolicy.get(poolName)?.get(policyId);
        if (!entry) {
          return {
            stageKey: poolName,
            mean: null,
            percentiles: null,
            matches: 0,
          };
        }
        return {
          stageKey: poolName,
          mean: entry.score,
          percentiles: entry.score_percentiles ?? null,
          matches: entry.matches,
        };
      }),
    }),
  );

  return (
    <details open className="group">
      <summary className="text-foreground-subtle hover:text-foreground cursor-pointer list-none text-sm font-semibold">
        <span className="group-open:hidden">
          Show stage performance &#x25B8;
        </span>
        <span className="hidden group-open:inline">
          Stage performance &#x25BE;
        </span>
      </summary>
      <div className="mt-2">
        <PlayersStageScoreChart
          stages={stages}
          series={series}
          initialFocusedPolicyIds={[policyVersionId]}
          chartHeight={320}
        />
      </div>
    </details>
  );
}
