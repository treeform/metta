import clsx from "clsx";

import { SoftmaxGuard } from "@observatory/components/SoftmaxGuard";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type {
  ScorePoliciesLeaderboardEntry,
  SeasonDetail,
} from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import {
  policyVersionRoute,
  seasonPlayersRoute,
} from "@observatory/lib/routes";
import {
  getPlayerStages,
  getSeasonStageContext,
} from "@observatory/lib/tournament/api";

import { PlayersStageScoreChart } from "../tournament/[seasonName]/players/PlayersStageScoreChart";
import {
  stageFlowLabel,
  stageLabel,
} from "../tournament/[seasonName]/stageSelection";
import { formatPolicyDisplay } from "../tournament/[seasonName]/utils";
import {
  buildUniverseGameCards,
  buildUniverseStageCards,
  pickUniverseSeason,
  type UniverseStageTone,
} from "./model";
import {
  buildUniverseStageChartSeries,
  buildUniverseStageChartStages,
  loadUniverseStageScoreStatsByPool,
} from "./scoreChartData";
import { UniverseCard } from "./UniverseCard";

function formatCount(value: number): string {
  return value.toLocaleString();
}

function formatOptionalCount(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : formatCount(value);
}

function formatPlacementScore(value: number): string {
  return Number.isInteger(value)
    ? value.toLocaleString()
    : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function formatStatus(status: string): string {
  return status.replaceAll("_", " ");
}

function formatUniverseHeroTitle(displayName: string): string {
  const normalized = displayName.replace(/\bvs\b\.?/g, "vs.");
  const spotlightName = normalized.replace(/\s+Tournament$/, "");
  return `Tournament: ${spotlightName}`;
}

function stageDisplayTitle(stage: {
  phaseLabel: string | null;
  shortTitle: string;
}): string {
  return stage.phaseLabel
    ? `${stage.phaseLabel}: ${stage.shortTitle}`
    : stage.shortTitle;
}

function stageStatusLabel(status: string): string {
  switch (status) {
    case "active":
      return "Live now";
    case "complete":
      return "Complete";
    case "pending":
      return "Queued";
    default:
      return formatStatus(status);
  }
}

function stageStatusClasses(status: string): string {
  switch (status) {
    case "active":
      return "bg-red-500/12 text-red-900 dark:bg-red-500/20 dark:text-red-100";
    case "complete":
      return "bg-emerald-500/12 text-emerald-900 dark:bg-emerald-500/20 dark:text-emerald-100";
    case "pending":
    default:
      return "bg-slate-500/12 text-slate-900 dark:bg-slate-500/20 dark:text-slate-100";
  }
}

function stageProgressFillClasses(status: string): string {
  switch (status) {
    case "active":
      return "bg-gradient-to-r from-red-500 via-orange-400 to-amber-300";
    case "complete":
      return "bg-gradient-to-r from-emerald-500 to-sky-400";
    case "pending":
    default:
      return "bg-gradient-to-r from-slate-400 to-slate-300 dark:from-slate-500 dark:to-slate-400";
  }
}

function stageToneClasses(tone: UniverseStageTone) {
  switch (tone) {
    case "playins":
      return {
        badge:
          "bg-amber-500/15 text-amber-900 dark:bg-amber-500/20 dark:text-amber-100",
        border:
          "border-amber-400/30 bg-gradient-to-b from-amber-500/16 to-transparent shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] dark:border-amber-600/40 dark:from-amber-500/14",
      };
    case "sampling":
      return {
        badge:
          "bg-sky-500/15 text-sky-900 dark:bg-sky-500/20 dark:text-sky-100",
        border:
          "border-sky-400/30 bg-gradient-to-b from-sky-500/16 to-transparent shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] dark:border-sky-600/40 dark:from-sky-500/14",
      };
    case "playoffs":
      return {
        badge:
          "bg-emerald-500/15 text-emerald-900 dark:bg-emerald-500/20 dark:text-emerald-100",
        border:
          "border-emerald-400/30 bg-gradient-to-b from-emerald-500/16 to-transparent shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] dark:border-emerald-600/40 dark:from-emerald-500/14",
      };
    case "scoring":
    default:
      return {
        badge:
          "bg-slate-500/15 text-slate-900 dark:bg-slate-500/20 dark:text-slate-100",
        border:
          "border-slate-400/30 bg-gradient-to-b from-slate-500/14 to-transparent shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] dark:border-slate-600/40 dark:from-slate-500/12",
      };
  }
}

function seasonStatusClasses(status: string) {
  switch (status) {
    case "in_progress":
      return "border border-emerald-400/25 bg-emerald-500/14 text-emerald-900 dark:border-emerald-500/25 dark:bg-emerald-500/18 dark:text-emerald-100";
    case "complete":
      return "border border-blue-400/25 bg-blue-500/14 text-blue-900 dark:border-blue-500/25 dark:bg-blue-500/18 dark:text-blue-100";
    default:
      return "border border-slate-400/25 bg-slate-500/14 text-slate-900 dark:border-slate-500/25 dark:bg-slate-500/18 dark:text-slate-100";
  }
}

function resolveLiveStage<
  T extends {
    status: string;
  },
>(stages: T[]): T | null {
  const active = stages.find((stage) => stage.status === "active");
  if (active) return active;

  for (let index = stages.length - 1; index >= 0; index -= 1) {
    if (stages[index].status === "complete") {
      return stages[index];
    }
  }

  return stages[0] ?? null;
}

type HeroMilestone = {
  label: string;
  value: string;
  detail: string;
};

function TopPlayersTable({
  entries,
}: {
  entries: ScorePoliciesLeaderboardEntry[];
}) {
  if (entries.length === 0) {
    return (
      <div className="text-foreground-muted py-6 text-sm">
        No ranked policies yet.
      </div>
    );
  }

  return (
    <Table theme="light">
      <TableHeader>
        <TH>Rank</TH>
        <TH>Player</TH>
        <TH>Placement Score</TH>
        <TH>Top Team Ranks</TH>
      </TableHeader>
      <TableBody>
        {entries.map((entry) => (
          <TR key={entry.policy.id}>
            <TD className="font-medium">{entry.rank}</TD>
            <TD>
              <StyledLink href={policyVersionRoute(entry.policy.id)}>
                {formatPolicyDisplay(entry)}
              </StyledLink>
            </TD>
            <TD>{formatPlacementScore(entry.placement_score)}</TD>
            <TD className="text-foreground-muted text-xs sm:text-sm">
              {entry.team_ranks.join(", ")}
            </TD>
          </TR>
        ))}
      </TableBody>
    </Table>
  );
}

export default async function UniversePage() {
  const repo = await getRepo();
  const seasons = await repo.getSeasons();
  const teamSeasonSummary = pickUniverseSeason(seasons, "team");

  if (!teamSeasonSummary) {
    return (
      <UniverseCard title="Universe">
        <div className="text-foreground-muted text-sm">
          No tournament seasons are configured yet.
        </div>
      </UniverseCard>
    );
  }

  const [seasonDetails, teamPolicies, stageContext] = await Promise.all([
    Promise.all(
      seasons.map((season) => repo.getSeason(season.name)),
    ) as Promise<SeasonDetail[]>,
    repo.getSeasonPolicies(teamSeasonSummary.name),
    getSeasonStageContext(repo, teamSeasonSummary.name),
  ]);
  const teamSeason = seasonDetails.find(
    (season) => season.name === teamSeasonSummary.name,
  );

  if (!teamSeason) {
    throw new Error(`Missing season detail for ${teamSeasonSummary.name}`);
  }

  if (!stageContext.progress) {
    throw new Error(
      `Universe requires tournament progress for ${teamSeasonSummary.name}`,
    );
  }

  const progress = stageContext.progress;
  const leaderboardPool =
    stageContext.scorePoliciesPool ?? teamSeason.leaderboard_pool;
  if (!leaderboardPool) {
    throw new Error(
      `Universe requires a leaderboard pool for ${teamSeasonSummary.name}`,
    );
  }
  const finalLeaderboard = (await repo.getSeasonStageLeaderboard(
    teamSeason.name,
    "score-policies",
    leaderboardPool,
  )) as ScorePoliciesLeaderboardEntry[];

  const playerStages = getPlayerStages(stageContext.stages, progress);
  const poolNames = playerStages.map((stage) => stage.name);
  const stageFlowByPool = new Map(
    progress.stage_flow.map((stage) => [stage.input_pool, stage] as const),
  );
  const stageKindByPool = new Map(
    progress.stage_flow.map((stage) => [stage.input_pool, stage.kind] as const),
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
  const featuredPlayerEntries = finalLeaderboard.slice(0, 9);
  const featuredPolicyIds = featuredPlayerEntries.map(
    (entry) => entry.policy.id,
  );
  const stageScoreStatsByPool = await loadUniverseStageScoreStatsByPool(
    repo,
    teamSeason.name,
    poolNames,
    stageKindByPool,
    featuredPolicyIds,
  );
  const policyLabelById = new Map(
    teamPolicies.map((policy) => [
      policy.policy.id,
      formatPolicyDisplay(policy),
    ]),
  );
  const policiesById = new Map(
    teamPolicies.map((policy) => [policy.policy.id, policy] as const),
  );
  const featuredPolicies = featuredPlayerEntries.map((entry) => {
    const policy = policiesById.get(entry.policy.id);
    if (!policy) {
      throw new Error(
        `Missing season policy ${entry.policy.id} for ${teamSeason.name}`,
      );
    }
    return policy;
  });
  const chartStages = buildUniverseStageChartStages(
    poolNames,
    stageLabelByPool,
    poolNames[poolNames.length - 1] ?? null,
  );
  const chartSeries = buildUniverseStageChartSeries(
    featuredPolicies,
    poolNames,
    stageScoreStatsByPool,
    policyLabelById,
  );
  const stageCards = buildUniverseStageCards(
    progress.stage_flow,
    stageContext.stages,
  );
  const gameCards = buildUniverseGameCards(seasonDetails).slice(0, 4);
  const liveStage = resolveLiveStage(stageCards);
  const latestPlayinsStage =
    [...stageCards].reverse().find((card) => card.tone === "playins") ?? null;
  const samplingStage =
    stageCards.find((card) => card.tone === "sampling") ?? null;
  const latestPlayoffStage =
    [...stageCards].reverse().find((card) => card.tone === "playoffs") ?? null;
  const liveStageProgress = liveStage
    ? liveStage.status === "complete"
      ? 100
      : liveStage.completionPct
    : 0;
  const heroStats = [
    {
      label: "Entrants",
      value: formatCount(teamSeason.entrant_count),
    },
    {
      label: "Matches",
      value: formatCount(teamSeason.match_count),
    },
    {
      label: "Sampled teams",
      value: formatOptionalCount(samplingStage?.exitCount),
    },
    {
      label: "Final board",
      value: formatCount(finalLeaderboard.length),
    },
  ];
  const heroDescription =
    "Cogs vs. Clips is a territory-control game: teams gather resources, claim junctions, and score by holding territory over time. Gear stations let policies switch between Miner, Aligner, Scrambler, and Scout; Aligners and Scramblers spend hearts to flip neutral or enemy junctions. The Clips push back automatically, so strong runs come from role coordination rather than any one policy.";
  const heroMilestones: HeroMilestone[] = [
    latestPlayinsStage?.exitCount === null ||
    latestPlayinsStage?.exitCount === undefined
      ? null
      : {
          label: "Play-ins",
          value: `${formatCount(latestPlayinsStage.exitCount)} policies advanced`,
          detail: `from ${formatCount(teamSeason.entrant_count)} open entrants`,
        },
    samplingStage?.exitCount === null || samplingStage?.exitCount === undefined
      ? null
      : {
          label: "Sampling",
          value: `${formatCount(samplingStage.exitCount)} teams seeded`,
          detail: "eight-player draws built from earlier results",
        },
    latestPlayoffStage?.exitCount === null ||
    latestPlayoffStage?.exitCount === undefined
      ? null
      : {
          label: "Playoffs",
          value: `${formatCount(latestPlayoffStage.exitCount)} finalists survived`,
          detail: `${formatCount(finalLeaderboard.length)} policies reached the final board`,
        },
  ].filter((milestone): milestone is HeroMilestone => milestone !== null);
  const liveStageMetrics = liveStage
    ? [
        {
          label: "matches",
          value: formatOptionalCount(
            liveStage.showMatchCount ? liveStage.matchCount : undefined,
          ),
        },
        {
          label: liveStage.entrantLabel.toLowerCase(),
          value: formatOptionalCount(liveStage.entrantCount),
        },
        {
          label:
            liveStage.exitLabel.toLowerCase() === "resulting policies"
              ? "final board"
              : liveStage.exitLabel.toLowerCase(),
          value: formatOptionalCount(liveStage.exitCount),
        },
      ]
    : [];

  return (
    <SoftmaxGuard>
      <div className="grid gap-5 p-[3px] xl:grid-cols-2 xl:items-stretch">
        <div className="space-y-3 xl:contents">
          <UniverseCard
            padding="sm"
            className="relative h-full overflow-hidden rounded-[1.75rem] border-white/10 shadow-[0_28px_70px_-42px_rgba(15,23,42,0.8)] xl:col-start-1 xl:row-start-1 dark:bg-[radial-gradient(circle_at_top_left,rgba(59,130,246,0.16),transparent_30%),radial-gradient(circle_at_82%_18%,rgba(148,163,184,0.1),transparent_24%),linear-gradient(135deg,rgba(15,23,42,0.98),rgba(2,6,23,0.98))]"
            contentClassName="relative flex h-full min-h-0 flex-col gap-4 p-4"
          >
            <div className="pointer-events-none absolute inset-0 rounded-[1.75rem] ring-1 ring-white/7 ring-inset" />
            <div className="absolute top-0 right-0 h-36 w-36 rounded-full bg-sky-400/10 blur-3xl" />
            <div className="absolute bottom-0 left-1/3 h-28 w-28 rounded-full bg-slate-300/10 blur-3xl dark:bg-slate-400/8" />
            <div className="relative flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-red-500/30 bg-red-500/10 px-3 py-1 text-[11px] font-semibold tracking-[0.18em] text-red-900 uppercase dark:text-red-100">
                <span className="relative flex h-2.5 w-2.5">
                  <span className="absolute inset-0 animate-ping rounded-full bg-red-500/65" />
                  <span className="relative h-2.5 w-2.5 rounded-full bg-red-500" />
                </span>
                Most Recent Tournament
              </span>
              <StyledLink
                href={seasonPlayersRoute(teamSeason.name, {
                  mode: "tournament",
                })}
                theme="muted"
                className="rounded-full border border-red-400/35 bg-red-500 px-3.5 py-1.5 text-xs font-semibold text-white no-underline shadow-[0_14px_34px_-24px_rgba(239,68,68,0.95)] transition-[background-color,transform,box-shadow] hover:-translate-y-px hover:bg-red-600 hover:text-white hover:shadow-[0_18px_40px_-24px_rgba(239,68,68,0.95)]"
              >
                Live players
              </StyledLink>
            </div>
            <div className="relative flex flex-1 flex-col gap-3">
              <div className="space-y-2">
                <h1 className="text-foreground text-2xl leading-tight font-bold tracking-tight">
                  {formatUniverseHeroTitle(teamSeason.display_name)}
                </h1>
                <p className="text-foreground-subtle max-w-2xl text-sm leading-5">
                  {heroDescription}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                {heroStats.map((stat) => (
                  <div
                    key={stat.label}
                    className="flex min-h-[3.7rem] flex-col items-center justify-center gap-1 rounded-[1.05rem] border border-white/10 bg-white/55 px-2 py-2 text-center shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] backdrop-blur-sm dark:bg-slate-950/30"
                  >
                    <div className="text-foreground text-[1.2rem] leading-none font-semibold">
                      {stat.value}
                    </div>
                    <div className="text-foreground-muted text-[10px] tracking-[0.18em] uppercase">
                      {stat.label}
                    </div>
                  </div>
                ))}
              </div>
              {liveStage && (
                <div className="space-y-2.5">
                  {heroMilestones.length > 0 && (
                    <div className="grid gap-2 sm:grid-cols-3">
                      {heroMilestones.map((milestone) => (
                        <div
                          key={milestone.label}
                          className="rounded-[1.15rem] border border-white/8 bg-white/40 px-3 py-2.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] backdrop-blur-sm dark:bg-white/[0.03]"
                        >
                          <div className="text-foreground-muted text-[10px] font-semibold tracking-[0.18em] uppercase">
                            {milestone.label}
                          </div>
                          <div className="text-foreground mt-1 text-sm leading-4 font-semibold">
                            {milestone.value}
                          </div>
                          <div className="text-foreground-muted mt-1 text-[11px] leading-4">
                            {milestone.detail}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="border-t border-white/10 pt-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={clsx(
                            "rounded-full px-2.5 py-1 text-[10px] font-semibold tracking-[0.14em] uppercase",
                            stageStatusClasses(liveStage.status),
                          )}
                        >
                          {stageStatusLabel(liveStage.status)}
                        </span>
                        <span className="text-foreground text-sm font-semibold">
                          {stageDisplayTitle(liveStage)}
                        </span>
                      </div>
                      <span className="bg-surface-alt text-foreground-muted rounded-full px-2 py-1 text-[11px] font-semibold">
                        Stage {liveStage.index}
                      </span>
                    </div>
                    <div className="mt-2 grid grid-cols-3 gap-1.5 text-[11px]">
                      {liveStageMetrics.map((stat) => (
                        <span
                          key={stat.label}
                          className="text-foreground-muted inline-flex min-w-0 items-center justify-center gap-1 rounded-full border border-white/9 bg-white/55 px-2 py-1 text-center shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] dark:bg-white/[0.04]"
                        >
                          <span className="text-foreground font-semibold">
                            {stat.value}
                          </span>
                          <span className="truncate">{stat.label}</span>
                        </span>
                      ))}
                    </div>
                    <div className="bg-border-subtle mt-2 h-1.5 overflow-hidden rounded-full">
                      <div
                        className={clsx(
                          "h-full rounded-full transition-[width]",
                          stageProgressFillClasses(liveStage.status),
                        )}
                        style={{
                          width: `${Math.max(
                            liveStageProgress,
                            liveStage.status === "active" ? 8 : 0,
                          )}%`,
                        }}
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>
          </UniverseCard>
          <div className="space-y-3">
            <UniverseCard
              title="Top Games"
              padding="md"
              className="rounded-[1.5rem] border-white/8 shadow-[0_20px_48px_-38px_rgba(15,23,42,0.78)] xl:col-start-1 xl:row-start-2"
              contentClassName="space-y-4"
            >
              <p className="text-foreground-muted text-sm">
                The main competition surfaces currently running across Universe.
              </p>
              <div className="space-y-3">
                {gameCards.map((card) => (
                  <StyledLink
                    key={card.href}
                    href={card.href}
                    theme="muted"
                    className="border-border hover:bg-surface-alt block rounded-[1.35rem] border bg-gradient-to-br from-white/55 to-white/10 p-4 no-underline shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] transition-[transform,border-color,box-shadow,background-color] hover:-translate-y-0.5 hover:border-blue-500/35 hover:shadow-[0_22px_44px_-34px_rgba(96,165,250,0.7)] dark:from-white/[0.04] dark:to-white/[0.01]"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-foreground text-base font-semibold">
                            {card.label}
                          </span>
                          <span className="text-foreground-muted text-[11px] tracking-[0.14em] uppercase">
                            {card.meta}
                          </span>
                        </div>
                        <p className="text-foreground-muted max-w-xl text-sm leading-5">
                          {card.summary}
                        </p>
                      </div>
                      <span
                        className={clsx(
                          "rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase",
                          seasonStatusClasses(card.status),
                        )}
                      >
                        {formatStatus(card.status)}
                      </span>
                    </div>
                    <div className="mt-4 grid gap-2 sm:grid-cols-3">
                      {[
                        {
                          label: "Active entrants",
                          value: formatCount(card.visibleEntrants),
                        },
                        {
                          label: "Matches",
                          value: formatCount(card.matchCount),
                        },
                        {
                          label: "Stages",
                          value: formatCount(card.stageCount),
                        },
                      ].map((stat) => (
                        <div
                          key={stat.label}
                          className="bg-surface-alt/80 border-border rounded-xl border px-3 py-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]"
                        >
                          <div className="text-foreground text-lg font-semibold">
                            {stat.value}
                          </div>
                          <div className="text-foreground-muted text-[11px] tracking-[0.12em] uppercase">
                            {stat.label}
                          </div>
                        </div>
                      ))}
                    </div>
                  </StyledLink>
                ))}
              </div>
            </UniverseCard>
          </div>
        </div>

        <div className="space-y-3 xl:contents">
          <UniverseCard
            padding="sm"
            className="relative h-full overflow-hidden rounded-[1.75rem] border-white/10 shadow-[0_28px_70px_-42px_rgba(15,23,42,0.8)] xl:col-start-2 xl:row-start-1 dark:bg-[radial-gradient(circle_at_top_right,rgba(56,189,248,0.16),transparent_28%),radial-gradient(circle_at_70%_18%,rgba(96,165,250,0.12),transparent_22%),linear-gradient(180deg,rgba(15,23,42,0.98),rgba(2,6,23,0.98))]"
            contentClassName="relative flex h-full flex-col gap-4 p-4"
          >
            <div className="pointer-events-none absolute inset-0 rounded-[1.75rem] ring-1 ring-white/7 ring-inset" />
            <div className="absolute top-0 left-1/2 h-32 w-32 -translate-x-1/2 rounded-full bg-sky-400/10 blur-3xl" />
            <div className="space-y-3">
              <div>
                <div className="text-foreground text-2xl leading-tight font-bold">
                  The Bracket
                </div>
                <p className="text-foreground-muted mt-1 text-xs">
                  Percentile spread and bracket progress for the tournament
                  field.
                </p>
              </div>
              <div className="rounded-[1.3rem] border border-white/8 bg-white/50 p-2.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] dark:bg-slate-950/22">
                {chartSeries.length > 0 ? (
                  <PlayersStageScoreChart
                    stages={chartStages}
                    series={chartSeries}
                    chartHeight={210}
                  />
                ) : (
                  <div className="text-foreground-muted py-6 text-sm">
                    No ranked policies yet.
                  </div>
                )}
              </div>
            </div>

            <div className="border-border shrink-0 space-y-2 border-t border-white/10 pt-3">
              <div className="overflow-x-auto pb-1">
                <div className="flex min-w-max gap-1">
                  {stageCards.map((card) => {
                    const tone = stageToneClasses(card.tone);
                    const progressWidth =
                      card.status === "complete" ? 100 : card.completionPct;
                    return (
                      <div
                        key={card.index}
                        className={clsx(
                          "w-[4.95rem] shrink-0 rounded-[1rem] border px-1.5 py-1.5 transition-transform",
                          tone.border,
                          card.status === "active"
                            ? "border-red-500/40 shadow-[0_16px_30px_-22px_rgba(239,68,68,0.9)]"
                            : "",
                        )}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span
                            className={clsx(
                              "rounded-full px-1 py-0.5 text-[6.5px] font-semibold tracking-[0.1em] uppercase",
                              tone.badge,
                            )}
                          >
                            {card.phaseLabel ?? "Scoring"}
                          </span>
                          <span
                            className={clsx(
                              "rounded-full px-1 py-0.5 text-[6.5px] font-semibold tracking-[0.1em] uppercase",
                              stageStatusClasses(card.status),
                            )}
                          >
                            {card.status === "active"
                              ? "Live"
                              : card.status === "complete"
                                ? "Done"
                                : "Next"}
                          </span>
                        </div>
                        <div className="mt-1 flex items-start justify-between gap-2">
                          <h3 className="text-foreground text-[9.5px] leading-[0.9rem] font-semibold">
                            {card.shortTitle}
                          </h3>
                          <span className="text-foreground-muted rounded-full bg-white/40 px-1 py-0.5 text-[7.5px] font-medium dark:bg-white/[0.05]">
                            {card.index}
                          </span>
                        </div>
                        <div className="bg-border-subtle mt-1 h-1 overflow-hidden rounded-full">
                          <div
                            className={clsx(
                              "h-full rounded-full",
                              stageProgressFillClasses(card.status),
                            )}
                            style={{
                              width: `${Math.max(
                                progressWidth,
                                card.status === "active" ? 8 : 0,
                              )}%`,
                            }}
                          />
                        </div>
                        <div className="text-foreground-muted mt-1 space-y-0.5 text-[7.5px] leading-[0.75rem]">
                          <div className="bg-surface/75 rounded-md border border-white/6 px-1 py-0.5">
                            <span className="text-foreground font-semibold">
                              {formatOptionalCount(
                                card.showMatchCount
                                  ? card.matchCount
                                  : undefined,
                              )}
                            </span>{" "}
                            matches
                          </div>
                          <div className="bg-surface/75 rounded-md border border-white/6 px-1 py-0.5">
                            <span className="text-foreground font-semibold">
                              {formatOptionalCount(card.entrantCount)}
                            </span>{" "}
                            in
                            <span className="text-foreground-muted/60">
                              {" "}
                              ·{" "}
                            </span>
                            <span className="text-foreground font-semibold">
                              {formatOptionalCount(card.exitCount)}
                            </span>{" "}
                            out
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </UniverseCard>

          <UniverseCard
            title="Top Players"
            padding="md"
            className="rounded-[1.5rem] border-white/8 shadow-[0_20px_48px_-38px_rgba(15,23,42,0.78)] xl:col-start-2 xl:row-start-2"
            contentClassName="space-y-4"
          >
            <p className="text-foreground-muted text-sm">
              Final-board standings from the latest completed scoring
              checkpoint.
            </p>
            <div className="overflow-hidden rounded-[1.25rem] border border-white/8 bg-white/45 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] dark:bg-white/[0.02]">
              <TopPlayersTable entries={featuredPlayerEntries} />
            </div>
          </UniverseCard>
        </div>
      </div>
    </SoftmaxGuard>
  );
}
