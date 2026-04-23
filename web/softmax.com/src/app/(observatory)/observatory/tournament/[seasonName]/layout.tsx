import { notFound } from "next/navigation";
import { FC, Suspense } from "react";

import { auth } from "@/lib/auth";
import { type LinkTab, LinkTabs } from "@observatory/components/LinkTabs";
import { Spinner } from "@observatory/components/Spinner";
import { GameDescription } from "@observatory/components/tournament/GameDescription";
import { TournamentDescriptionMeta } from "@observatory/components/tournament/TournamentDescriptionMeta";
import type {
  ScorePoliciesLeaderboardEntry,
  SeasonDetail,
} from "@observatory/lib/api";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { ApiError } from "@observatory/lib/repo";
import { getRepo } from "@observatory/lib/repo/server";
import {
  matchesRoute,
  seasonLeaderboardRoute,
  seasonPlayersRoute,
  seasonTeamsRoute,
} from "@observatory/lib/routes";
import { getSeasonStageContext } from "@observatory/lib/tournament/api";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";
import { parseDatetime } from "@observatory/utils/datetime";

import { CollapsibleChart } from "./CollapsibleChart";
import { FreeplayStanding } from "./FreeplayStanding";
import { LiveRefresh } from "./LiveRefresh";
import { StageProgress } from "./StageProgress";
import { TournamentStageChart } from "./TournamentStageChart";
import { TournamentStanding } from "./TournamentStanding";
import { defaultSelectedStage } from "./stageSelection";

const SEASON_STATUS_LABELS: Record<SeasonDetail["status"], string> = {
  not_started: "Not started",
  in_progress: "In progress",
  complete: "Complete",
};

const SEASON_STATUS_BADGE_CLASSES: Record<SeasonDetail["status"], string> = {
  not_started: "border-border text-foreground-muted bg-transparent",
  in_progress: "border-ink-sage/40 text-ink-sage bg-transparent",
  complete: "border-ink-navy/40 text-ink-navy bg-transparent",
};

const formatTimestamp = (iso: string) => {
  const dt = parseDatetime(iso);
  if (!dt) return "—";
  return dt.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
};

const formatAutoRollHour = (hourUtc: number) => {
  const d = new Date();
  d.setUTCHours(hourUtc, 0, 0, 0);
  return d.toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
};

const SeasonDetails: FC<{ seasonName: string }> = async ({ seasonName }) => {
  const repo = await getRepo();
  const season = await repo.getSeason(seasonName);
  if (!season) {
    return notFound();
  }

  return (
    <div className="space-y-1">
      <ServerDebugDrain />
      <div className="flex flex-wrap items-baseline gap-2">
        <h1 className="text-foreground m-0 font-serif text-2xl font-bold">
          {season.display_name}
        </h1>
        <span
          className={`inline-flex items-center rounded-full border px-1.5 py-0 text-[11px] font-medium ${SEASON_STATUS_BADGE_CLASSES[season.status]}`}
        >
          {SEASON_STATUS_LABELS[season.status]}
        </span>
        {!season.public && (
          <span className="inline-flex items-center rounded-full border border-yellow-500/40 px-1.5 py-0 text-[11px] font-medium text-yellow-700 dark:text-yellow-300">
            private
          </span>
        )}
        <span className="text-foreground-muted text-sm">
          {season.entrant_count} entrant
          {season.entrant_count !== 1 ? "s" : ""}
          {season.active_entrant_count !== season.entrant_count
            ? ` (${season.active_entrant_count} active)`
            : ""}
        </span>
        <TournamentDescriptionMeta season={season} />
      </div>
      {(season.summary || season.auto_roll_hour_utc != null) && (
        <div className="text-foreground-muted text-sm">
          {season.summary}
          {season.auto_roll_hour_utc != null && (
            <span>
              {season.summary ? " " : ""}
              Auto-rolls daily at{" "}
              {formatAutoRollHour(season.auto_roll_hour_utc)} after completion.
            </span>
          )}
        </div>
      )}
      {season.game_description && (
        <GameDescription description={season.game_description} />
      )}
    </div>
  );
};

export default async function SeasonPage({
  params,
  children,
}: LayoutProps<"/observatory/tournament/[seasonName]">) {
  const { seasonName } = await params;

  const repo = await getRepo();
  let stageContext: Awaited<ReturnType<typeof getSeasonStageContext>>;
  try {
    stageContext = await getSeasonStageContext(repo, seasonName);
  } catch (err) {
    if (err instanceof ApiError) {
      return (
        <div className="text-foreground-muted py-16 text-center">
          Season not found
        </div>
      );
    }
    throw err;
  }

  const mode: SeasonTabMode = stageContext.teamSeason
    ? "tournament"
    : "freeplay";

  const stageKindsByPool = stageContext.progress
    ? Object.fromEntries(
        stageContext.progress.stage_flow.map((stage) => [
          stage.input_pool,
          stage.kind,
        ]),
      )
    : undefined;

  const hasScorePolicies = stageContext.progress?.stage_flow.some(
    (stage) => stage.kind === "score_policies",
  );
  const tabs: LinkTab[] = [
    {
      id: "players",
      label: "Players",
      href: seasonPlayersRoute(seasonName, { mode }),
    },
    {
      id: "matches",
      label: "Matches",
      href: matchesRoute(seasonName, { mode }),
      ...(stageContext.progress
        ? { allowedStageKinds: ["team_eval", "policy_eval"] }
        : {}),
    },
    ...(stageContext.hasTeams
      ? [
          {
            id: "teams",
            label: "Teams",
            href: seasonTeamsRoute(seasonName, { mode }),
            ...(stageContext.progress
              ? { allowedStageKinds: ["team_eval"] }
              : {}),
          },
        ]
      : []),
    ...(hasScorePolicies
      ? [
          {
            id: "tournament",
            label: "Tournament",
            href: seasonLeaderboardRoute(seasonName, { mode }),
            allowedStageKinds: ["score_policies"],
          },
        ]
      : []),
  ];

  const hasActiveStage =
    stageContext.progress?.started === true &&
    (stageContext.progress.stage_flow ?? []).some(
      (s) => s.status !== "complete",
    );

  // Fetch per-stage top 3 and final tournament podium
  type PodiumEntry = {
    rank: number;
    name: string | null;
    version: number | null;
    policyId?: string;
  };
  const stagePodiums: Record<string, PodiumEntry[]> = {};

  // Fetch user's season policies (needed for standings)
  const session = await auth();
  const userId = session?.user?.id ?? null;
  const mySeasonPolicies = userId
    ? await repo.getSeasonPolicies(seasonName, { mine: true })
    : [];
  const myPolicyIds = new Set(mySeasonPolicies.map((p) => p.policy.id));

  type UserStandingEntry = {
    policyId: string;
    name: string | null;
    version: number | null;
    rank: number;
    totalRanked: number;
    /** Short label for the furthest stage reached */
    stageLabel: string;
    stagePool: string;
    stageIndex: number;
    score: number | null;
  };
  let userStandings: UserStandingEntry[] = [];

  // Build stage label lookup from stage flow
  const stageFlowByPool = new Map(
    (stageContext.progress?.stage_flow ?? []).map((s) => [s.input_pool, s]),
  );
  function shortStageLabel(pool: string): string {
    const flow = stageFlowByPool.get(pool);
    if (!flow) return pool;
    const colonIdx = flow.name.indexOf(":");
    return colonIdx > 0 ? flow.name.slice(colonIdx + 1).trim() : flow.name;
  }

  // Per-stage top 3 from completed regular stages
  const completedRegularPools = stageContext.progress
    ? stageContext.progress.stage_flow
        .filter(
          (s) =>
            s.status === "complete" &&
            (s.kind === "policy_eval" || s.kind === "team_eval"),
        )
        .map((s) => s.input_pool)
    : [];
  if (completedRegularPools.length > 0) {
    const stageLeaderboards = await Promise.all(
      completedRegularPools.map((pool) =>
        repo
          .getSeasonStageLeaderboard(seasonName, "policy", pool)
          .then((entries) => ({ pool, entries })),
      ),
    );
    for (const { pool, entries } of stageLeaderboards) {
      stagePodiums[pool] = entries.slice(0, 5).map((e, i) => ({
        rank: i + 1,
        name: e.policy.name,
        version: e.policy.version,
        policyId: e.policy.id,
      }));
    }

    // Track each user policy's furthest stage (highest stage index)
    if (myPolicyIds.size > 0) {
      const bestByPolicy = new Map<string, UserStandingEntry>();
      for (const { pool, entries } of stageLeaderboards) {
        const stageIndex = stageFlowByPool.get(pool)?.index ?? 0;
        for (const e of entries) {
          if (!myPolicyIds.has(e.policy.id)) continue;
          const existing = bestByPolicy.get(e.policy.id);
          const existingIndex = existing
            ? (stageFlowByPool.get(
                completedRegularPools.find(
                  (p) => shortStageLabel(p) === existing.stageLabel,
                ) ?? "",
              )?.index ?? 0)
            : -1;
          if (!existing || stageIndex > existingIndex) {
            bestByPolicy.set(e.policy.id, {
              policyId: e.policy.id,
              name: e.policy.name,
              version: e.policy.version,
              rank: e.rank,
              totalRanked: entries.length,
              stageLabel: shortStageLabel(pool),
              stagePool: pool,
              stageIndex,
              score: e.score,
            });
          }
        }
      }
      // Sort by furthest stage first (higher = better), then by rank within same stage
      userStandings = [...bestByPolicy.values()].sort(
        (a, b) => b.stageIndex - a.stageIndex || a.rank - b.rank,
      );
    }
  }

  // Final tournament podium from score-policies placement ranking
  if (stageContext.scorePoliciesPool) {
    const entries = (await repo.getSeasonStageLeaderboard(
      seasonName,
      "score-policies",
      stageContext.scorePoliciesPool,
    )) as ScorePoliciesLeaderboardEntry[];

    stagePodiums[stageContext.scorePoliciesPool] = entries
      .slice(0, 5)
      .map((e) => ({
        rank: e.rank,
        name: e.policy.name,
        version: e.policy.version,
        policyId: e.policy.id,
      }));

    // Override standings for policies that made it to score-policies
    if (myPolicyIds.size > 0) {
      const label = shortStageLabel(stageContext.scorePoliciesPool);
      for (const e of entries) {
        if (!myPolicyIds.has(e.policy.id)) continue;
        const idx = userStandings.findIndex((s) => s.policyId === e.policy.id);
        const scorePoliciesIndex =
          (stageFlowByPool.get(stageContext.scorePoliciesPool)?.index ??
            completedRegularPools.length) + 1;
        const entry: UserStandingEntry = {
          policyId: e.policy.id,
          name: e.policy.name,
          version: e.policy.version,
          rank: e.rank,
          totalRanked: entries.length,
          stageLabel: label,
          stagePool: stageContext.scorePoliciesPool,
          stageIndex: scorePoliciesIndex,
          score: e.placement_score,
        };
        if (idx >= 0) userStandings[idx] = entry;
        else userStandings.push(entry);
      }
      userStandings.sort(
        (a, b) => b.stageIndex - a.stageIndex || a.rank - b.rank,
      );
    }
  }

  return (
    <div className="space-y-3">
      <LiveRefresh active={hasActiveStage} />
      <Suspense fallback={<Spinner />}>
        <SeasonDetails seasonName={seasonName} />
      </Suspense>
      <div className="border-border border-t" />
      {!stageContext.teamSeason && (
        <Suspense>
          <FreeplayStanding seasonName={seasonName} />
        </Suspense>
      )}
      {stageContext.teamSeason && (
        <Suspense>
          <TournamentStanding seasonName={seasonName} />
        </Suspense>
      )}
      {stageContext.progress && (
        <div className="grid gap-4 md:grid-cols-[1fr_1fr]">
          <Suspense>
            <StageProgress
              stageFlow={stageContext.progress.stage_flow}
              stages={stageContext.progress.stages}
              defaultStage={defaultSelectedStage(
                stageContext.progress.stages,
                stageContext.progress.stage_flow,
                stageContext.progress.started,
              )}
              started={stageContext.progress.started}
              stagePodiums={stagePodiums}
              scorePoliciesPool={stageContext.scorePoliciesPool ?? undefined}
              userStandings={userStandings}
            />
          </Suspense>
          <Suspense fallback={<Spinner />}>
            <CollapsibleChart>
              <TournamentStageChart seasonName={seasonName} />
            </CollapsibleChart>
          </Suspense>
        </div>
      )}
      <Suspense>
        <LinkTabs
          tabs={tabs}
          stageKindsByPool={stageKindsByPool}
          defaultStage={stageContext.selectedStage}
        />
      </Suspense>
      {children}
    </div>
  );
}

export async function generateMetadata({
  params,
}: LayoutProps<"/observatory/tournament/[seasonName]">) {
  const { seasonName } = await params;
  return {
    title: `Season ${seasonName} | Softmax Dashboard`,
  };
}
