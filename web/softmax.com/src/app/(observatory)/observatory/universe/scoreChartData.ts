import type { PolicySummary, Repo } from "@observatory/lib/repo";
import type { TournamentStageFlowEntry } from "@observatory/lib/tournament/stages";

import type { PolicyStageSeries } from "../tournament/[seasonName]/players/PlayersStageScoreChart";

export type UniverseStageScoreStats = {
  mean: number;
  stddev: number | null;
  percentiles: Record<number, number>;
};

const TEAM_PAGE_SIZE = 200;

function calculatePercentile(
  values: number[],
  percentile: number,
): number | null {
  if (values.length === 0) return null;
  if (values.length === 1) return values[0];
  const sorted = [...values].sort((left, right) => left - right);
  const index =
    (Math.max(0, Math.min(100, percentile)) / 100) * (sorted.length - 1);
  const lower = Math.floor(index);
  const upper = Math.ceil(index);
  if (lower === upper) return sorted[lower];
  const weight = index - lower;
  return sorted[lower] * (1 - weight) + sorted[upper] * weight;
}

function calculateSampleStddev(values: number[], mean: number): number | null {
  if (values.length === 0) {
    return null;
  }
  if (values.length === 1) {
    return 0;
  }

  const squaredDistanceSum = values.reduce(
    (sum, value) => sum + (value - mean) ** 2,
    0,
  );
  return Math.sqrt(squaredDistanceSum / (values.length - 1));
}

function percentileStepsForCount(scoreCount: number): number[] {
  const allSteps = Array.from({ length: 19 }, (_, i) => (i + 1) * 5);
  const n = Math.min(scoreCount, allSteps.length);
  if (n >= allSteps.length) {
    return allSteps;
  }
  if (n > 1) {
    return Array.from(
      { length: n },
      (_, i) => allSteps[Math.round((i * (allSteps.length - 1)) / (n - 1))],
    );
  }
  return [allSteps[Math.floor(allSteps.length / 2)]];
}

function buildUniverseStageScoreStats(
  scores: number[],
): UniverseStageScoreStats {
  const mean = scores.reduce((sum, score) => sum + score, 0) / scores.length;
  return {
    mean,
    stddev: calculateSampleStddev(scores, mean),
    percentiles: Object.fromEntries(
      percentileStepsForCount(scores.length)
        .map((percentile) => [
          percentile,
          calculatePercentile(scores, percentile),
        ])
        .filter(([, value]) => value !== null),
    ),
  };
}

async function loadTeamScoresForPolicy(
  repo: Repo,
  seasonName: string,
  poolName: string,
  policyId: string,
): Promise<number[]> {
  const scores: number[] = [];
  let offset = 0;
  while (true) {
    const page = await repo.getSeasonTeams(seasonName, {
      pool_name: poolName,
      policy_version_id: policyId,
      limit: TEAM_PAGE_SIZE,
      offset,
    });
    scores.push(
      ...page.flatMap((team) => (team.score === null ? [] : [team.score])),
    );
    if (page.length < TEAM_PAGE_SIZE) {
      return scores;
    }
    offset += TEAM_PAGE_SIZE;
  }
}

export async function loadUniverseStageScoreStatsByPool(
  repo: Repo,
  seasonName: string,
  poolNames: string[],
  stageKindByPool: ReadonlyMap<string, TournamentStageFlowEntry["kind"]>,
  policyIds: readonly string[],
): Promise<Map<string, Map<string, UniverseStageScoreStats>>> {
  const selectedPolicyIds = [...new Set(policyIds)];
  if (selectedPolicyIds.length === 0) {
    return new Map(
      poolNames.map((poolName) => [
        poolName,
        new Map<string, UniverseStageScoreStats>(),
      ]),
    );
  }

  return new Map(
    await Promise.all(
      poolNames.map(
        async (
          poolName,
        ): Promise<readonly [string, Map<string, UniverseStageScoreStats>]> => {
          const stageKind = stageKindByPool.get(poolName);
          if (stageKind === "team_eval") {
            const statsByPolicy = new Map<string, UniverseStageScoreStats>();
            await Promise.all(
              selectedPolicyIds.map(async (policyId) => {
                const scores = await loadTeamScoresForPolicy(
                  repo,
                  seasonName,
                  poolName,
                  policyId,
                );
                if (scores.length > 0) {
                  statsByPolicy.set(
                    policyId,
                    buildUniverseStageScoreStats(scores),
                  );
                }
              }),
            );
            return [poolName, statsByPolicy] as const;
          }

          const selectedPolicyIdSet = new Set(selectedPolicyIds);
          const leaderboard = await repo.getSeasonStageLeaderboard(
            seasonName,
            "policy",
            poolName,
          );
          return [
            poolName,
            new Map(
              leaderboard
                .filter((entry) => selectedPolicyIdSet.has(entry.policy.id))
                .map((entry) => [
                  entry.policy.id,
                  {
                    mean: entry.score,
                    stddev: entry.score_stddev ?? null,
                    percentiles: entry.score_percentiles ?? {},
                  },
                ]),
            ),
          ] as const;
        },
      ),
    ),
  );
}

export function buildUniverseStageChartStages(
  poolNames: string[],
  stageLabelByPool: ReadonlyMap<string, string>,
  selectedStage: string | null,
): Array<{ key: string; label: string; selected: boolean }> {
  return poolNames.map((poolName) => ({
    key: poolName,
    label: stageLabelByPool.get(poolName) ?? poolName,
    selected: selectedStage === poolName,
  }));
}

export function buildUniverseStageChartSeries(
  policies: readonly PolicySummary[],
  poolNames: string[],
  stageScoreStatsByPool: ReadonlyMap<
    string,
    Map<string, UniverseStageScoreStats>
  >,
  policyLabelById: ReadonlyMap<string, string>,
): PolicyStageSeries[] {
  return policies.map((policy) => {
    const poolStatusByName = new Map(
      policy.pools.map((pool) => [pool.pool_name, pool] as const),
    );
    return {
      policyId: policy.policy.id,
      policyLabel: policyLabelById.get(policy.policy.id) ?? policy.policy.id,
      points: poolNames.map((poolName) => ({
        stageKey: poolName,
        mean:
          stageScoreStatsByPool.get(poolName)?.get(policy.policy.id)?.mean ??
          null,
        percentiles:
          stageScoreStatsByPool.get(poolName)?.get(policy.policy.id)
            ?.percentiles ?? null,
        matches: poolStatusByName.get(poolName)?.completed ?? 0,
      })),
    };
  });
}
