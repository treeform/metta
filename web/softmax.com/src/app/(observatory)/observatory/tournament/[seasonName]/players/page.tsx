import { createLoader, parseAsString } from "nuqs/server";

import { auth } from "@/lib/auth";

import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import {
  getPlayerStages,
  getSeasonStageContext,
} from "@observatory/lib/tournament/api";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { StartTournamentButton } from "../StartTournamentButton";
import { stageFlowLabel, stageLabel } from "../stageSelection";
import { formatPolicyDisplay } from "../utils";
import { EntryPoolSection, type EntryPoolEntry } from "./EntryPoolSection";
import {
  PlayersSortableTable,
  type PlayersTableRow,
  type PlayersTableStageCell,
} from "./PlayersSortableTable";
import { compareMissingLast } from "./scoreSort";
import { SubmitForm } from "./SubmitForm";

const parseSearchParams = createLoader({ stage: parseAsString });

type PlayersPageProps = {
  params: Promise<{ seasonName: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

type PolicyStageStats = {
  mean: number;
  stddev: number | null;
  percentiles: Record<number, number>;
};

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

export default async function PlayersPage({
  params,
  searchParams,
}: PlayersPageProps) {
  const { seasonName } = await params;
  const parsed = await parseSearchParams(searchParams);
  const repo = await getRepo();
  const [session, season, policies, stageContext] = await Promise.all([
    auth(),
    repo.getSeason(seasonName),
    repo.getSeasonPolicies(seasonName),
    getSeasonStageContext(repo, seasonName, parsed.stage),
  ]);
  const myPolicies = session?.user?.id
    ? await repo.getSeasonPolicies(seasonName, { mine: true })
    : [];
  const myPolicyIds = myPolicies.map((p) => p.policy.id);
  const myFirstPolicyName = myPolicies[0]?.policy.name;
  const existingPolicyVersionIds = new Set(policies.map((p) => p.policy.id));
  const selectedStage = stageContext.selectedStage;
  const selectedFlowStage = selectedStage
    ? stageContext.progress?.stage_flow.find(
        (stage) => stage.input_pool === selectedStage,
      )
    : null;
  const selectedStageStatus = selectedFlowStage?.status ?? null;
  const tournamentNotStarted = stageContext.progress?.started !== true;

  if (tournamentNotStarted) {
    return (
      <div className="space-y-4">
        <ServerDebugDrain />
        <StartTournamentButton
          seasonName={seasonName}
          policyCount={policies.length}
        />
        <SubmitForm
          seasonName={seasonName}
          existingPolicyVersionIds={existingPolicyVersionIds}
        />
      </div>
    );
  }

  const playerStages = getPlayerStages(
    stageContext.stages,
    stageContext.progress,
  );
  const poolNames =
    stageContext.progress && playerStages.length > 0
      ? playerStages.map((stage) => stage.name)
      : selectedStage
        ? [selectedStage]
        : season.pools.map((pool) => pool.name);
  const stageFlowByPool = new Map(
    (stageContext.progress?.stage_flow ?? []).map((stage) => [
      stage.input_pool,
      stage,
    ]),
  );
  const stageKindByPool = new Map(
    (stageContext.progress?.stage_flow ?? []).map((stage) => [
      stage.input_pool,
      stage.kind,
    ]),
  );
  const stageLabelByPool = new Map(
    poolNames.map((poolName) => {
      const stageFlow = stageFlowByPool.get(poolName);
      return [
        poolName,
        stageFlow ? stageFlowLabel(stageFlow) : stageLabel(poolName),
      ] as const;
    }),
  );
  const selectedDisplayStage =
    selectedStage && poolNames.includes(selectedStage) ? selectedStage : null;
  const showPendingState =
    selectedStage !== null && selectedStageStatus === "pending";
  const showEmptyState = policies.length === 0;
  const shouldRenderPlayerTable = !showPendingState && !showEmptyState;
  const policyLabelById = new Map(
    policies.map((policy) => [policy.policy.id, formatPolicyDisplay(policy)]),
  );
  const teamPageSize = 200;
  const stageScoreStatsByPool = shouldRenderPlayerTable
    ? new Map(
        await Promise.all(
          poolNames.map(
            async (
              poolName,
            ): Promise<readonly [string, Map<string, PolicyStageStats>]> => {
              const stageKind = stageKindByPool.get(poolName);
              if (stageKind === "team_eval") {
                const teams: Awaited<ReturnType<typeof repo.getSeasonTeams>> =
                  [];
                let offset = 0;
                while (true) {
                  // Team stage leaderboard endpoint defaults to top-N results; use full team pages for ranking.
                  const page = await repo.getSeasonTeams(seasonName, {
                    pool_name: poolName,
                    limit: teamPageSize,
                    offset,
                  });
                  teams.push(...page);
                  if (page.length < teamPageSize) break;
                  offset += teamPageSize;
                }
                const scoresByPolicy = new Map<string, number[]>();
                for (const team of teams) {
                  if (team.score === null) continue;
                  for (const cog of team.cogs) {
                    const scores = scoresByPolicy.get(cog.policy.id);
                    if (scores) {
                      scores.push(team.score);
                    } else {
                      scoresByPolicy.set(cog.policy.id, [team.score]);
                    }
                  }
                }
                const statsByPolicy = new Map<string, PolicyStageStats>();
                for (const [policyId, scores] of scoresByPolicy) {
                  if (scores.length === 0) {
                    continue;
                  }
                  const mean =
                    scores.reduce((sum, score) => sum + score, 0) /
                    scores.length;
                  const sortedScores = [...scores].sort(
                    (left, right) => left - right,
                  );
                  const allSteps = Array.from(
                    { length: 19 },
                    (_, i) => (i + 1) * 5,
                  );
                  const n = Math.min(scores.length, allSteps.length);
                  const steps =
                    n >= allSteps.length
                      ? allSteps
                      : n > 1
                        ? Array.from(
                            { length: n },
                            (_, i) =>
                              allSteps[
                                Math.round(
                                  (i * (allSteps.length - 1)) / (n - 1),
                                )
                              ],
                          )
                        : [allSteps[Math.floor(allSteps.length / 2)]];
                  statsByPolicy.set(policyId, {
                    mean,
                    stddev: calculateSampleStddev(scores, mean),
                    percentiles: Object.fromEntries(
                      steps
                        .map((p) => [p, calculatePercentile(sortedScores, p)])
                        .filter(([, v]) => v !== null),
                    ),
                  });
                }
                return [poolName, statsByPolicy] as const;
              }

              const leaderboard = await repo.getSeasonStageLeaderboard(
                seasonName,
                "policy",
                poolName,
              );
              return [
                poolName,
                new Map(
                  leaderboard.map((entry) => [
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
      )
    : new Map<string, Map<string, PolicyStageStats>>();
  const defaultPolicySort = (
    a: (typeof policies)[number],
    b: (typeof policies)[number],
  ) => {
    for (const poolName of [...poolNames].reverse()) {
      const aScore = stageScoreStatsByPool
        .get(poolName)
        ?.get(a.policy.id)?.mean;
      const bScore = stageScoreStatsByPool
        .get(poolName)
        ?.get(b.policy.id)?.mean;
      const byScore = compareMissingLast(aScore, bScore);
      if (byScore !== 0) return byScore;
    }
    if (a.entered_at !== b.entered_at)
      return b.entered_at.localeCompare(a.entered_at);
    return a.policy.id.localeCompare(b.policy.id);
  };
  const defaultSortedPolicies = shouldRenderPlayerTable
    ? [...policies].sort(defaultPolicySort)
    : policies;
  const stageColumns = shouldRenderPlayerTable
    ? poolNames.map((poolName) => ({
        key: poolName,
        label: stageLabelByPool.get(poolName) ?? poolName,
        selected: selectedDisplayStage === poolName,
      }))
    : [];
  const tableRows: PlayersTableRow[] = shouldRenderPlayerTable
    ? defaultSortedPolicies.map((policy, index) => {
        const poolStatusMap = Object.fromEntries(
          policy.pools.map((pool) => [pool.pool_name, pool]),
        );
        const stages: Record<string, PlayersTableStageCell> =
          Object.fromEntries(
            poolNames.map((poolName) => {
              const pool = poolStatusMap[poolName];
              if (!pool) {
                return [
                  poolName,
                  {
                    hasPool: false,
                    mean: null,
                    stddev: null,
                    percentiles: null,
                    completed: 0,
                    failed: 0,
                    pending: 0,
                  },
                ] satisfies [string, PlayersTableStageCell];
              }

              const stageStats = stageScoreStatsByPool
                .get(poolName)
                ?.get(policy.policy.id);
              return [
                poolName,
                {
                  hasPool: true,
                  mean: stageStats?.mean ?? null,
                  stddev: stageStats?.stddev ?? null,
                  percentiles: stageStats?.percentiles ?? null,
                  completed: pool.completed,
                  failed: pool.failed,
                  pending: pool.pending,
                },
              ] satisfies [string, PlayersTableStageCell];
            }),
          );

        return {
          policyId: policy.policy.id,
          policyLabel:
            policyLabelById.get(policy.policy.id) ??
            formatPolicyDisplay(policy),
          enteredAt: policy.entered_at,
          enteredAtLabel: formatRelativeTime(policy.entered_at),
          stages,
          defaultRank: index,
        };
      })
    : [];
  const entryPoolName = season.entry_pool;
  const entryPoolEntries: EntryPoolEntry[] = entryPoolName
    ? policies
        .flatMap((policy) => {
          const inEntryPool = policy.pools.some(
            (pool) => pool.pool_name === entryPoolName,
          );
          if (!inEntryPool) return [];
          return [
            {
              policy,
              enteredAt: policy.entered_at,
            } satisfies EntryPoolEntry,
          ];
        })
        .sort((a, b) => b.enteredAt.localeCompare(a.enteredAt))
    : [];
  return (
    <div className="space-y-4">
      <ServerDebugDrain />
      {entryPoolName && (
        <EntryPoolSection
          entryPoolName={entryPoolName}
          entries={entryPoolEntries}
        />
      )}
      {showPendingState ? (
        <div className="text-foreground-muted py-4">
          This stage has not started yet.
        </div>
      ) : showEmptyState ? (
        <div className="text-foreground-muted py-4">
          No players submitted yet
        </div>
      ) : (
        <div className="space-y-4">
          {season?.status === "complete" ? (
            myPolicyIds.length > 0 ? (
              <p className="text-foreground-muted text-sm">
                This tournament is complete. You had{" "}
                <a
                  href="#my-first-row"
                  className="font-semibold underline decoration-1 underline-offset-2"
                >
                  {myPolicyIds.length} polic
                  {myPolicyIds.length === 1 ? "y" : "ies"}
                </a>{" "}
                entered.
              </p>
            ) : null
          ) : myPolicyIds.length > 0 ? (
            <div className="space-y-2">
              <p className="text-foreground text-sm">
                You have{" "}
                <a
                  href="#my-first-row"
                  className="font-semibold underline decoration-1 underline-offset-2"
                >
                  {myPolicyIds.length} polic
                  {myPolicyIds.length === 1 ? "y" : "ies"}
                </a>{" "}
                in this tournament.
              </p>
              <CopyCodeBlock
                label="Submit a new version from Claude Code"
                code={`cogames upload --policy "class=your.PolicyClass" --name "${myFirstPolicyName ?? "$USER.my-policy"}" --season "${seasonName}"`}
              />
            </div>
          ) : (
            <div className="space-y-2">
              <p className="text-foreground text-sm">
                <span className="font-semibold">Join the tournament</span> —
                build a policy in Claude Code, then submit it:
              </p>
              <CopyCodeBlock
                code={`cogames upload --policy "class=your.PolicyClass" --name "$USER.my-policy" --season "${seasonName}"`}
              />
            </div>
          )}
          <PlayersSortableTable
            seasonName={seasonName}
            showEnteredColumn={false}
            columns={stageColumns}
            rows={tableRows}
            highlightedPolicyIds={myPolicyIds}
            initialFocusedPolicyIds={myPolicyIds}
            firstHighlightedRowId="my-first-row"
          />
        </div>
      )}
    </div>
  );
}
