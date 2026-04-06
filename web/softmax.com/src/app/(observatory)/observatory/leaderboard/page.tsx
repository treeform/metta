import { Metadata } from "next";
import { createLoader, parseAsString } from "nuqs/server";

import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";
import { Card } from "@observatory/components/Card";
import { InkSection } from "@observatory/components/InkSection";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import type {
  LeaderboardEntry,
  PolicyRow,
  SeasonSummary,
  SeasonVersionInfo,
  StageStats,
} from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import { matchesRoute, policyVersionRoute } from "@observatory/lib/routes";
import {
  getPlayerStages,
  getSeasonStageContext,
} from "@observatory/lib/tournament/api";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";
import { buildStageProgressItems } from "@observatory/lib/tournament/viewModels";

import { StageProgress } from "../tournament/[seasonName]/StageProgress";
import {
  stageFlowLabel,
  stageLabel,
} from "../tournament/[seasonName]/stageSelection";
import { formatPolicyDisplay } from "../tournament/[seasonName]/utils";
import {
  PlayersSortableTable,
  type PlayersTableRow,
  type PlayersTableStageCell,
} from "../tournament/[seasonName]/players/PlayersSortableTable";
import {
  PlayersStageScoreChart,
  type PolicyStageSeries,
} from "../tournament/[seasonName]/players/PlayersStageScoreChart";
import { compareMissingLast } from "../tournament/[seasonName]/players/scoreSort";
import {
  LeaderboardSeasonAdminControls,
  LeaderboardSeasonSelect,
} from "./LeaderboardSeasonSelect";
import { LeaderboardTable } from "./LeaderboardTable";
import { LeaderboardSeasonVersionSelect } from "./LeaderboardSeasonVersionSelect";
import { resolveLatestSubmittedSeason } from "./resolveLatestSubmittedSeason";

const parseSearchParams = createLoader({
  season: parseAsString,
  stage: parseAsString,
  show_all: parseAsString,
});

const COLLAPSED_LEADERBOARD_SIZE = 10;

type PolicyStageStats = {
  mean: number;
  stddev: number | null;
  percentiles: Record<number, number>;
};

type SeasonOverviewItem = {
  description: string;
  entrantCount: number | null;
  entrantLabel: string;
  exitCount: number | null;
  exitLabel: string;
  index: number;
  inputPool: string;
  matchCount: number;
  showMatchCount: boolean;
  status: "active" | "complete" | "pending";
  title: string;
};

type DedupedLeaderboardEntry = LeaderboardEntry & {
  displayRank: number;
};

function formatSeasonRef(
  name: string,
  version: number | null,
  canonical: boolean,
) {
  return version && !canonical ? `${name}:v${version}` : name;
}

function parseSeasonRef(seasonRef: string | null) {
  if (!seasonRef) {
    return { name: null, version: null };
  }
  const vIdx = seasonRef.lastIndexOf(":v");
  if (vIdx > 0) {
    const name = seasonRef.slice(0, vIdx);
    const version = Number(seasonRef.slice(vIdx + 2));
    if (Number.isFinite(version)) {
      return { name, version };
    }
  }
  const colonIdx = seasonRef.lastIndexOf(":");
  if (colonIdx > 0) {
    const name = seasonRef.slice(0, colonIdx);
    const version = Number(seasonRef.slice(colonIdx + 1));
    if (Number.isFinite(version)) {
      return { name, version };
    }
  }
  return { name: seasonRef, version: null };
}

function formatSeasonVersionInfoLabel(version: SeasonVersionInfo): string {
  return version.canonical ? "Latest version" : `v${version.version}`;
}

async function getAllPolicies(repo: Awaited<ReturnType<typeof getRepo>>) {
  const pageSize = 200;
  const entries: PolicyRow[] = [];

  for (let offset = 0; ; offset += pageSize) {
    const response = await repo.getPolicies({ limit: pageSize, offset });
    entries.push(...response.entries);
    if (
      entries.length >= response.total_count ||
      response.entries.length < pageSize
    ) {
      break;
    }
  }

  return entries;
}

async function getAllVersionsForPolicy(
  repo: Awaited<ReturnType<typeof getRepo>>,
  policyId: string,
) {
  const pageSize = 200;
  const entries: Awaited<
    ReturnType<typeof repo.getVersionsForPolicy>
  >["entries"] = [];

  for (let offset = 0; ; offset += pageSize) {
    const response = await repo.getVersionsForPolicy(policyId, {
      limit: pageSize,
      offset,
    });
    entries.push(...response.entries);
    if (
      entries.length >= response.total_count ||
      response.entries.length < pageSize
    ) {
      break;
    }
  }

  return entries;
}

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
  if (values.length === 0) return null;
  if (values.length === 1) return 0;

  const squaredDistanceSum = values.reduce(
    (sum, value) => sum + (value - mean) ** 2,
    0,
  );
  return Math.sqrt(squaredDistanceSum / (values.length - 1));
}

function buildStageStatsOverviewItems(
  stages: StageStats[],
): SeasonOverviewItem[] {
  return stages.map((stage, index) => {
    const nextStage = stages[index + 1];
    return {
      description: "Policies in this stage are evaluated and ranked by score.",
      entrantCount: stage.policy_count,
      entrantLabel: "Policies in stage",
      exitCount: nextStage?.policy_count ?? stage.policy_count,
      exitLabel: nextStage ? "Advance to next stage" : "Policies scored",
      index: index + 1,
      inputPool: stage.name,
      matchCount: stage.match_count,
      showMatchCount: stage.match_count > 0,
      status:
        stage.match_count > 0 && stage.completion_pct < 100
          ? "active"
          : "complete",
      title: stageLabel(stage.name),
    };
  });
}

function selectSeason(
  seasons: SeasonSummary[],
  selectedSeasonName: string | null,
  fallbackSeasonName: string | null,
  mySeasonNames: Set<string>,
) {
  if (selectedSeasonName) {
    const explicitSeason = seasons.find(
      (season) => season.name === selectedSeasonName,
    );
    if (explicitSeason) {
      return explicitSeason;
    }
  }

  if (fallbackSeasonName) {
    const fallbackSeason = seasons.find(
      (season) => season.name === fallbackSeasonName,
    );
    if (fallbackSeason) {
      return fallbackSeason;
    }
  }

  return (
    seasons.find(
      (season) => season.is_default && mySeasonNames.has(season.name),
    ) ??
    seasons.find((season) => mySeasonNames.has(season.name)) ??
    seasons.find((season) => season.is_default) ??
    seasons[0] ??
    null
  );
}

function getSeasonChoices(seasons: SeasonSummary[]) {
  const bestByName = new Map<string, SeasonSummary>();
  for (const season of seasons) {
    const current = bestByName.get(season.name);
    if (
      !current ||
      (season.canonical && !current.canonical) ||
      (season.canonical === current.canonical &&
        season.version > current.version)
    ) {
      bestByName.set(season.name, season);
    }
  }
  return [...bestByName.values()].sort((left, right) =>
    left.display_name.localeCompare(right.display_name),
  );
}

async function dedupeLeaderboardByPolicy(
  repo: Awaited<ReturnType<typeof getRepo>>,
  entries: LeaderboardEntry[],
): Promise<DedupedLeaderboardEntry[]> {
  if (entries.length <= 1) {
    return entries.map((entry, index) => ({
      ...entry,
      displayRank: index + 1,
    }));
  }

  const versions = await repo.getPolicyVersionsBatch(
    entries.map((entry) => entry.policy.id),
  );
  const policyIdByVersionId = new Map(
    versions.map((version) => [version.id, version.policy_id]),
  );
  const bestEntryByPolicyId = new Map<string, LeaderboardEntry>();

  for (const entry of entries) {
    const policyId =
      policyIdByVersionId.get(entry.policy.id) ?? entry.policy.id;
    const current = bestEntryByPolicyId.get(policyId);
    if (
      !current ||
      entry.rank < current.rank ||
      (entry.rank === current.rank && entry.score > current.score)
    ) {
      bestEntryByPolicyId.set(policyId, entry);
    }
  }

  return [...bestEntryByPolicyId.values()]
    .sort((left, right) => {
      if (left.rank !== right.rank) return left.rank - right.rank;
      if (left.score !== right.score) return right.score - left.score;
      return left.policy.id.localeCompare(right.policy.id);
    })
    .map((entry, index) => ({
      ...entry,
      displayRank: index + 1,
    }));
}

export default async function LeaderboardPage({
  searchParams,
}: PageProps<"/observatory/leaderboard">) {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) {
    throw new Error("Missing Softmax Dashboard session");
  }

  const user = await loadUserById(userId);
  if (!user) {
    throw new Error(`User not found: ${userId}`);
  }

  const parsed = await parseSearchParams(searchParams);
  const repo = await getRepo();
  const fallbackSeasonName = await resolveLatestSubmittedSeason();
  const showAllLeaderboard = parsed.show_all === "1";
  const {
    name: selectedSeasonNameFromQuery,
    version: selectedSeasonVersionFromQuery,
  } = parseSeasonRef(parsed.season);

  const seasons = await repo.getSeasons();
  const visibleSeasons = user.isSoftmaxTeamMember
    ? seasons
    : seasons.filter((season) => season.public);
  const seasonChoices = getSeasonChoices(visibleSeasons);

  if (seasonChoices.length === 0) {
    return (
      <StandardPageLayout>
        <div className="text-foreground-muted py-12 text-center">
          No seasons found.
        </div>
      </StandardPageLayout>
    );
  }

  const allPolicies = await getAllPolicies(repo);
  const myPolicies = allPolicies.filter((policy) => policy.user_id === userId);
  const myPolicyVersions = (
    await Promise.all(
      myPolicies.map((policy) => getAllVersionsForPolicy(repo, policy.id)),
    )
  ).flat();
  const myPolicyVersionIdSet = new Set(
    myPolicyVersions.map((version) => version.id),
  );
  const membershipsByVersion = await Promise.all(
    myPolicyVersions.map(async (version) => ({
      memberships: await repo.getPolicyMemberships(version.id).catch(() => []),
      versionId: version.id,
    })),
  );
  const mySeasonSummaryByName = new Map<
    string,
    { lastSubmittedAt: string | null; policyVersionIds: Set<string> }
  >();
  for (const { memberships, versionId } of membershipsByVersion) {
    for (const membership of memberships) {
      const current = mySeasonSummaryByName.get(membership.season_name);
      if (current) {
        current.policyVersionIds.add(versionId);
        if (
          current.lastSubmittedAt === null ||
          membership.created_at > current.lastSubmittedAt
        ) {
          current.lastSubmittedAt = membership.created_at;
        }
      } else {
        mySeasonSummaryByName.set(membership.season_name, {
          lastSubmittedAt: membership.created_at,
          policyVersionIds: new Set([versionId]),
        });
      }
    }
  }
  const mySeasonNames = new Set(mySeasonSummaryByName.keys());

  const selectedSeason = selectSeason(
    seasonChoices,
    selectedSeasonNameFromQuery,
    fallbackSeasonName,
    mySeasonNames,
  );
  if (!selectedSeason) {
    return (
      <StandardPageLayout>
        <div className="text-foreground-muted py-12 text-center">
          No season selected.
        </div>
      </StandardPageLayout>
    );
  }

  const versionsForSelectedSeason: SeasonVersionInfo[] = (
    await repo.getSeasonVersions(selectedSeason.name)
  )
    .filter(() => user.isSoftmaxTeamMember || selectedSeason.public)
    .sort((left, right) => right.version - left.version);
  const selectedSeasonVersion =
    (selectedSeasonVersionFromQuery !== null
      ? versionsForSelectedSeason.find(
          (version) => version.version === selectedSeasonVersionFromQuery,
        )
      : null) ??
    versionsForSelectedSeason.find((version) => version.canonical) ??
    versionsForSelectedSeason[0] ??
    null;
  const selectedSeasonRef = selectedSeasonVersion
    ? formatSeasonRef(
        selectedSeason.name,
        selectedSeasonVersion.version,
        selectedSeasonVersion.canonical,
      )
    : selectedSeason.name;

  const [seasonDetail, seasonPolicies, stageContext, leaderboard] =
    await Promise.all([
      repo.getSeason(selectedSeasonRef),
      repo.getSeasonPolicies(selectedSeasonRef),
      getSeasonStageContext(repo, selectedSeasonRef, parsed.stage),
      repo.getSeasonLeaderboard(selectedSeasonRef),
    ]);
  const myBestRankBySeason = new Map<string, number | null>();
  await Promise.all(
    [...mySeasonSummaryByName.entries()].map(async ([seasonName, summary]) => {
      const seasonLeaderboard =
        seasonName === selectedSeason.name &&
        selectedSeasonRef === selectedSeason.name
          ? leaderboard
          : await repo.getSeasonLeaderboard(seasonName).catch(() => []);
      let bestRank: number | null = null;
      for (const entry of seasonLeaderboard) {
        if (!summary.policyVersionIds.has(entry.policy.id)) {
          continue;
        }
        if (bestRank === null || entry.rank < bestRank) {
          bestRank = entry.rank;
        }
      }
      myBestRankBySeason.set(seasonName, bestRank);
    }),
  );

  const mode: SeasonTabMode = stageContext.teamSeason
    ? "tournament"
    : "freeplay";
  const mySubmittedPolicyIds = seasonPolicies
    .filter((policy) => myPolicyVersionIdSet.has(policy.policy.id))
    .map((policy) => policy.policy.id);
  const mySubmittedPolicyIdSet = new Set(mySubmittedPolicyIds);

  const selectedStage = stageContext.selectedStage;
  const playerStages = getPlayerStages(
    stageContext.stages,
    stageContext.progress,
  );
  const poolNames =
    stageContext.progress && playerStages.length > 0
      ? playerStages.map((stage) => stage.name)
      : selectedStage
        ? [selectedStage]
        : seasonDetail.pools.map((pool) => pool.name);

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

  const stageScoreStatsByPool = new Map(
    await Promise.all(
      poolNames.map(
        async (
          poolName,
        ): Promise<readonly [string, Map<string, PolicyStageStats>]> => {
          const stageKind = stageKindByPool.get(poolName);
          if (stageKind === "team_eval") {
            const teams: Awaited<ReturnType<typeof repo.getSeasonTeams>> = [];
            const pageSize = 200;
            for (let offset = 0; ; offset += pageSize) {
              const page = await repo.getSeasonTeams(selectedSeasonRef, {
                pool_name: poolName,
                limit: pageSize,
                offset,
              });
              teams.push(...page);
              if (page.length < pageSize) {
                break;
              }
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
              if (scores.length === 0) continue;
              const mean =
                scores.reduce((sum, score) => sum + score, 0) / scores.length;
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
                            Math.round((i * (allSteps.length - 1)) / (n - 1))
                          ],
                      )
                    : [allSteps[Math.floor(allSteps.length / 2)]];

              statsByPolicy.set(policyId, {
                mean,
                stddev: calculateSampleStddev(scores, mean),
                percentiles: Object.fromEntries(
                  steps
                    .map((step) => [
                      step,
                      calculatePercentile(sortedScores, step),
                    ])
                    .filter(([, value]) => value !== null),
                ),
              });
            }

            return [poolName, statsByPolicy] as const;
          }

          const stageLeaderboard = await repo.getSeasonStageLeaderboard(
            selectedSeasonRef,
            "policy",
            poolName,
          );

          return [
            poolName,
            new Map(
              stageLeaderboard.map((entry) => [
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

  const sortedPolicies = [...seasonPolicies].sort((left, right) => {
    const leftIsMine = mySubmittedPolicyIdSet.has(left.policy.id);
    const rightIsMine = mySubmittedPolicyIdSet.has(right.policy.id);
    if (leftIsMine !== rightIsMine) {
      return leftIsMine ? -1 : 1;
    }

    for (const poolName of [...poolNames].reverse()) {
      const leftScore = stageScoreStatsByPool
        .get(poolName)
        ?.get(left.policy.id)?.mean;
      const rightScore = stageScoreStatsByPool
        .get(poolName)
        ?.get(right.policy.id)?.mean;
      const byScore = compareMissingLast(leftScore, rightScore);
      if (byScore !== 0) return byScore;
    }

    if (left.entered_at !== right.entered_at) {
      return right.entered_at.localeCompare(left.entered_at);
    }
    return left.policy.id.localeCompare(right.policy.id);
  });

  const tableRows: PlayersTableRow[] = sortedPolicies.map((policy, index) => {
    const poolStatusMap = Object.fromEntries(
      policy.pools.map((pool) => [pool.pool_name, pool]),
    );
    const stages: Record<string, PlayersTableStageCell> = Object.fromEntries(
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
      policyLabel: formatPolicyDisplay(policy),
      enteredAt: policy.entered_at,
      enteredAtLabel: policy.entered_at,
      stages,
      defaultRank: index,
    };
  });

  const chartStages = poolNames.map((poolName) => ({
    key: poolName,
    label: stageLabelByPool.get(poolName) ?? poolName,
    selected: selectedStage === poolName,
  }));
  const chartSeries: PolicyStageSeries[] = tableRows.map((row) => ({
    policyId: row.policyId,
    policyLabel: row.policyLabel,
    points: poolNames.map((poolName) => {
      const stage = row.stages[poolName];
      return {
        stageKey: poolName,
        mean: stage?.hasPool ? stage.mean : null,
        percentiles: stage?.hasPool ? stage.percentiles : null,
        matches: stage?.hasPool ? stage.completed : 0,
      };
    }),
  }));

  const selectedFlowStage = selectedStage
    ? stageContext.progress?.stage_flow.find(
        (stage) => stage.input_pool === selectedStage,
      )
    : null;
  const defaultStage =
    selectedStage ??
    stageContext.progress?.stage_flow[0]?.input_pool ??
    poolNames[0] ??
    "";

  const selectorSeasons = seasonChoices.map((season) => ({
    bestRank: myBestRankBySeason.get(season.name) ?? null,
    compatVersion: season.compat_version ?? null,
    displayName: season.display_name,
    id: season.id,
    isMine: mySeasonNames.has(season.name),
    lastSubmittedAt:
      mySeasonSummaryByName.get(season.name)?.lastSubmittedAt ?? null,
    name: season.name,
    submittedPolicyCount:
      mySeasonSummaryByName.get(season.name)?.policyVersionIds.size ?? 0,
    version: season.version,
  }));
  const selectedSeasonForSelector =
    selectorSeasons.find((season) => season.name === selectedSeason.name) ??
    selectorSeasons[0];
  const versionOptions = versionsForSelectedSeason.map((version) => ({
    canonical: version.canonical,
    label: formatSeasonVersionInfoLabel(version),
    value: version.version,
  }));
  const stageProgressItems = stageContext.progress
    ? buildStageProgressItems(
        stageContext.progress.stage_flow,
        stageContext.stages,
      )
    : buildStageStatsOverviewItems(stageContext.stages);
  const dedupedLeaderboard = await dedupeLeaderboardByPolicy(repo, leaderboard);
  const leaderboardTableEntries = dedupedLeaderboard.map((entry) => ({
    displayRank: entry.displayRank,
    matches: entry.matches,
    policyId: entry.policy.id,
    policyLabel: formatPolicyDisplay(entry),
    score: entry.score,
  }));
  const policyHrefByPolicyId = Object.fromEntries(
    dedupedLeaderboard.map((entry) => [
      entry.policy.id,
      policyVersionRoute(entry.policy.id),
    ]),
  );
  const matchHrefByPolicyId = Object.fromEntries(
    dedupedLeaderboard.map((entry) => [
      entry.policy.id,
      matchesRoute(selectedSeasonRef, {
        mode,
        policy_version_ids: [entry.policy.id],
      }),
    ]),
  );

  return (
    <StandardPageLayout>
      <InkSection numeral="I." title="Choose Season" id="choose-season">
        <div className="space-y-3">
          <div className="flex items-start gap-2.5">
            <LeaderboardSeasonSelect
              seasons={selectorSeasons}
              value={selectedSeason.name}
              showControls={false}
            />
            <LeaderboardSeasonVersionSelect
              seasonName={selectedSeason.name}
              value={selectedSeasonVersion?.version ?? null}
              versions={versionOptions}
            />
          </div>
          <LeaderboardSeasonAdminControls season={selectedSeasonForSelector} />
        </div>
      </InkSection>

      <InkSection numeral="II." title="Overall Rankings" id="overall-rankings">
        <Card>
          <LeaderboardTable
            collapsedSize={COLLAPSED_LEADERBOARD_SIZE}
            entries={leaderboardTableEntries}
            initialShowAll={showAllLeaderboard}
            matchHrefByPolicyId={matchHrefByPolicyId}
            policyHrefByPolicyId={policyHrefByPolicyId}
            submittedPolicyIds={Array.from(mySubmittedPolicyIdSet)}
          />
        </Card>
      </InkSection>

      {stageProgressItems.length > 0 ? (
        <InkSection
          numeral="III."
          title="How This Season Works"
          id="how-this-season-works"
        >
          <Card>
            <div className="mb-4 grid gap-3 lg:grid-cols-2">
              {stageProgressItems.map((item) => (
                <div
                  key={item.inputPool}
                  className="border-border bg-surface rounded-xl border p-4 shadow-sm"
                >
                  <div className="mb-3 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-foreground-muted text-[11px] font-semibold tracking-[0.12em] uppercase">
                        Stage {item.index}
                      </div>
                      <div className="text-foreground mt-1 text-base leading-tight font-semibold">
                        {item.title}
                      </div>
                    </div>
                    <span className="bg-surface-alt text-foreground-muted shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase">
                      {item.status}
                    </span>
                  </div>
                  <div className="mb-3 grid grid-cols-2 gap-2">
                    <div className="bg-surface-alt rounded-lg px-3 py-2">
                      <div className="text-foreground text-lg leading-none font-semibold">
                        {item.entrantCount?.toLocaleString() ?? "—"}
                      </div>
                      <div className="text-foreground-muted mt-1 text-[11px] leading-tight">
                        {item.entrantLabel}
                      </div>
                    </div>
                    <div className="bg-surface-alt rounded-lg px-3 py-2">
                      <div className="text-foreground text-lg leading-none font-semibold">
                        {item.exitCount?.toLocaleString() ?? "—"}
                      </div>
                      <div className="text-foreground-muted mt-1 text-[11px] leading-tight">
                        {item.exitLabel}
                      </div>
                    </div>
                  </div>
                  <div className="text-foreground-muted text-sm leading-snug">
                    {item.description}
                  </div>
                  {item.showMatchCount ? (
                    <div className="text-foreground-muted mt-3 text-xs">
                      Matches:{" "}
                      <span className="text-foreground">
                        {item.status === "pending"
                          ? "—"
                          : item.matchCount.toLocaleString()}
                      </span>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
            <div className="text-foreground-muted mb-4 text-sm leading-relaxed">
              Each card shows how many policies entered a stage and how many
              move on. Use the match-count links in the table below to open the
              filtered matches behind a stage score and then watch replays.
            </div>
            {stageContext.progress && defaultStage ? (
              <StageProgress
                stageFlow={stageContext.progress.stage_flow}
                stages={stageContext.stages}
                defaultStage={defaultStage}
                started={stageContext.progress.started}
              />
            ) : null}
          </Card>
        </InkSection>
      ) : null}

      {chartSeries.length > 0 ? (
        <InkSection
          numeral="IV."
          title="Rankings by Stage"
          id="rankings-by-stage"
        >
          <Card>
            <PlayersStageScoreChart
              stages={chartStages}
              series={chartSeries}
              initialFocusedPolicyIds={mySubmittedPolicyIds}
            />
          </Card>
        </InkSection>
      ) : null}

      {tableRows.length > 0 ? (
        <InkSection
          numeral="V."
          title="Policies and Stage Scores"
          id="policies-and-stage-scores"
        >
          <Card>
            <PlayersSortableTable
              seasonName={selectedSeasonRef}
              mode={mode}
              hasTournamentProgress={Boolean(stageContext.progress)}
              showEnteredColumn={false}
              columns={chartStages}
              rows={tableRows}
              highlightedPolicyIds={mySubmittedPolicyIds}
              initialFocusedPolicyIds={mySubmittedPolicyIds}
            />
          </Card>
        </InkSection>
      ) : null}

      {selectedFlowStage?.status === "pending" ? (
        <div className="text-foreground-muted text-sm">
          This stage has not started yet.
        </div>
      ) : null}
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "Leaderboard | Softmax Dashboard",
};
