import { auth } from "@/lib/auth";

import { getRepo } from "@observatory/lib/repo/server";
import { getSeasonStageContext } from "@observatory/lib/tournament/api";
import { formatPolicyVersion } from "@observatory/utils/format";

import {
  PlayersStageScoreChart,
  type PolicyStageSeries,
} from "./players/PlayersStageScoreChart";
import { getPlayerStages } from "@observatory/lib/tournament/api";
import { stageLabel } from "./stageSelection";

export async function TournamentStageChart({
  seasonName,
}: {
  seasonName: string;
}) {
  const [repo, session] = await Promise.all([getRepo(), auth()]);
  const stageContext = await getSeasonStageContext(repo, seasonName);
  const progress = stageContext.progress;
  if (!progress?.started) return null;

  const playerStages = getPlayerStages(stageContext.stages, progress);
  const poolNames =
    playerStages.length > 0
      ? playerStages.map((s) => s.name)
      : stageContext.stages.map((s) => s.name);

  if (poolNames.length === 0) return null;

  const stageFlowByPool = new Map(
    (progress.stage_flow ?? []).map((s) => [s.input_pool, s]),
  );

  // Fetch leaderboards for all pools in parallel, drop empty stages
  const allLeaderboards = await Promise.all(
    poolNames.map(async (poolName) => {
      const entries = await repo.getSeasonStageLeaderboard(
        seasonName,
        "policy",
        poolName,
      );
      return { poolName, entries };
    }),
  );
  const leaderboards = allLeaderboards.filter((lb) => lb.entries.length > 0);
  const activePoolNames = leaderboards.map((lb) => lb.poolName);

  // Build short stage labels for the chart x-axis
  const stages = activePoolNames.map((poolName) => {
    const flow = stageFlowByPool.get(poolName);
    let label: string;
    if (flow) {
      const colonIdx = flow.name.indexOf(":");
      const shortName =
        colonIdx > 0 ? flow.name.slice(colonIdx + 1).trim() : flow.name;
      label = `${flow.index}. ${shortName}`;
    } else {
      label = stageLabel(poolName);
    }
    return { key: poolName, label, selected: false };
  });

  // Collect all policies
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

  // Index entries by pool -> policyId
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

  // Build series
  const series: PolicyStageSeries[] = Array.from(policyMap.entries()).map(
    ([policyId, info]) => ({
      policyId,
      policyLabel: formatPolicyVersion(
        info.name && info.version != null
          ? { name: info.name, version: info.version }
          : null,
        policyId,
      ),
      points: activePoolNames.map((poolName) => {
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

  // Find user's policy IDs for initial focus
  const myPolicies = session?.user?.id
    ? await repo.getSeasonPolicies(seasonName, { mine: true })
    : [];
  const myPolicyIds = myPolicies.map((p) => p.policy.id);

  return (
    <PlayersStageScoreChart
      stages={stages}
      series={series}
      initialFocusedPolicyIds={myPolicyIds}
    />
  );
}
