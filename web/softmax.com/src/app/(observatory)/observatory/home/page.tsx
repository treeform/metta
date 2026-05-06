import { Metadata } from "next";
import Link from "next/link";
import { ReactNode, Suspense } from "react";

import { AgentPromptCard, PromptCopyCard } from "@/components/PromptCopyCard";
import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";
import { InkSection } from "@observatory/components/InkSection";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { MyDashboardContent } from "@observatory/components/MyDashboardContent";
import type {
  FreeplayResultEntry,
  LeaderboardEntry,
  MyDashboardResponse,
  MyHomeSummary,
  SeasonMatchSummary,
  SeasonSummary,
  VoRTimeSeriesResponse,
} from "@observatory/lib/repo";
import { getRepo } from "@observatory/lib/repo/server";
import {
  myPoliciesRoute,
  seasonLeaderboardRoute,
  seasonRoute,
  tournamentRoute,
} from "@observatory/lib/routes";
import { buildPolicyDetailHref } from "@observatory/utils/buildPolicyDetailHref";
import {
  formatRelativeTime,
  formatRelativeTimeLong,
} from "@observatory/utils/datetime";

import { ScrollAnchorLink } from "./ScrollAnchorLink";

const README_URL = "https://github.com/Metta-AI/cogames/blob/main/README.md";
const INSTALL_COMMAND = "pip install cogames";

function formatPolicyName(name: string | null, version: number | null) {
  const policyName = name?.trim() || "Unnamed policy";
  return version !== null ? `${policyName}:v${version}` : policyName;
}

function getFirstName(name: string | null | undefined) {
  const trimmed = name?.trim();
  if (!trimmed) return "there";
  return trimmed.split(/\s+/)[0] || "there";
}

function seasonMode(
  tournamentType: SeasonSummary["tournament_type"],
): "freeplay" | "tournament" {
  return tournamentType === "freeplay" ? "freeplay" : "tournament";
}

const homeCardClassName = "bg-surface rounded-xl";
const homeCardShadowStyle = {
  boxShadow: "0 8px 18px rgba(0, 0, 0, 0.06)",
} satisfies React.CSSProperties;

function GetStartedCard({
  icon,
  title,
  accentColor,
  children,
}: {
  icon: ReactNode;
  title: string;
  accentColor: string;
  children: ReactNode;
}) {
  return (
    <section
      className={`${homeCardClassName} px-3.5 py-3`}
      style={homeCardShadowStyle}
    >
      <div className="min-w-0 space-y-1.5">
        <div
          className="flex items-center gap-2.5"
          style={{ color: accentColor }}
        >
          <div
            aria-hidden="true"
            style={{ width: "2rem", height: "2rem", strokeWidth: 1.95 }}
          >
            {icon}
          </div>
          <p
            className="m-0 leading-none font-semibold"
            style={{
              font: "700 clamp(1.12rem, 2.2vw, 1.32rem)/1.02 'Merriweather Sans', sans-serif",
            }}
          >
            {title}
          </p>
        </div>
        <div className="min-w-0 space-y-3">{children}</div>
      </div>
    </section>
  );
}

function AgentSquiggleIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ width: "100%", height: "100%" }}
    >
      <path
        d="M10.2 9.2c2-1.5 9.2-1.5 11.3-.1 1.8 1.2 2.5 2.9 2.5 5.6v3c0 2.8-.9 4.7-3 5.6-2 .8-8.4.8-10.5 0-2.2-.9-3.1-2.7-3.1-5.6v-2.9c0-2.8.8-4.5 2.8-5.6Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M16.2 4.4c0 1.4 0 2.6.1 3.6"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M12.5 14.8c.6-.5 1.4-.7 2.1-.7"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18.6 14.6c.4-.4 1-.6 1.6-.5"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M12.7 20.2c1.2 1.1 5.4 1 6.8-.1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M8.2 12.8c-.6.1-1.3.5-1.7 1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M24 13.2c.5.1 1.1.5 1.4 1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function HumanSquiggleIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ width: "100%", height: "100%" }}
    >
      <path
        d="M16.2 4.6c4-.1 6.9 3.1 6.5 7.1-.4 3.7-3.2 6.4-6.7 6.2-3.9-.1-6.6-3.3-6.3-7.1.3-3.5 3.1-6.1 6.5-6.2Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M10.1 26c.8-3.8 3.2-6.4 6.2-6.6 3.6-.2 6.2 2.2 7.3 6"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M11.9 7.5c.8-1.2 2.2-2 3.9-2.2"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M13.1 22.1c.9.7 2 .9 3.2.9 1.5 0 2.6-.4 3.6-1.1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

type HeaderStatus =
  | {
      type: "ranked";
      rank: number;
      totalRanked: number;
      seasonName: string;
      poolName: string;
      seasonHref: string;
    }
  | { type: "failing"; failedCount: number }
  | { type: "awaiting" }
  | {
      type: "previous";
      rank: number;
      seasonName: string;
      poolName: string;
      seasonHref: string;
      prevVersion: number;
    };

type HeroPolicy = {
  policy_name: string | null;
  policy_version: number | null;
  policy_version_id: string;
  /** Pre-computed from best_policy — avoids leaderboard re-derivation */
  rank?: number;
  seasonName?: string;
};

/** Renders inline status text for the h1 sentence (no wrapper element). */
function HeaderStatusInline({
  status,
  heroPolicy,
}: {
  status: HeaderStatus | null;
  heroPolicy: HeroPolicy;
}) {
  if (!status) return <>.</>;

  if (status.type === "ranked") {
    return (
      <>
        {" "}
        ranks{" "}
        <Link href={status.seasonHref} className="ink-link">
          #{status.rank}
        </Link>{" "}
        in{" "}
        <Link href={status.seasonHref} className="ink-link">
          {status.seasonName}
        </Link>{" "}
        {status.poolName}.
      </>
    );
  }

  if (status.type === "failing") {
    return (
      <>
        {" "}
        has failed{" "}
        <span className="text-ink-terracotta">
          {status.failedCount} {status.failedCount === 1 ? "match" : "matches"}
        </span>
        . Check your policy for errors.
      </>
    );
  }

  if (status.type === "awaiting") {
    return <> is awaiting matches.</>;
  }

  if (status.type === "previous") {
    return (
      <>
        {" "}
        is new. Your previous best,{" "}
        <Link
          href={buildPolicyDetailHref(heroPolicy.policy_name, {
            version: status.prevVersion,
          })}
          className="ink-link"
        >
          v{status.prevVersion}
        </Link>
        , ranks{" "}
        <Link href={status.seasonHref} className="ink-link">
          #{status.rank}
        </Link>{" "}
        in{" "}
        <Link href={status.seasonHref} className="ink-link">
          {status.seasonName}
        </Link>{" "}
        {status.poolName}.
      </>
    );
  }

  return <>.</>;
}

async function fetchSharedData(
  dashboard: MyDashboardResponse,
  homeSummary: MyHomeSummary,
  seasons: SeasonSummary[],
) {
  const repo = await getRepo();
  const liveSeasonNames = new Set(
    seasons.filter((s) => s.status === "in_progress").map((s) => s.name),
  );
  let displaySeasonRef: string | null = null;
  for (const p of dashboard.policies) {
    for (const s of p.seasons) {
      if (s.retired || !liveSeasonNames.has(s.season_name)) continue;
      if (!displaySeasonRef) displaySeasonRef = s.season_name;
    }
  }
  displaySeasonRef ??=
    homeSummary.best_policy?.season_ref ??
    homeSummary.current_season_name ??
    null;

  // Use latest version IDs from dashboard (already fetched) instead of
  // querying all 2000 historical versions. Only latest versions per lineage
  // are needed for match lookups — the VoR chart and freeplay data cover history.
  const userVersionIds = dashboard.policies.map((p) => p.latest_version_id);
  const userSeasonNames = new Set<string>();
  for (const p of dashboard.policies) {
    for (const s of p.seasons) {
      userSeasonNames.add(s.season_name);
    }
  }
  if (displaySeasonRef) userSeasonNames.add(displaySeasonRef);

  // Fetch freeplay results from ALL user seasons so VoR data covers every
  // tournament type the user has entered (not just the display season).
  const freeplaySeasons = [...userSeasonNames];
  if (displaySeasonRef && !freeplaySeasons.includes(displaySeasonRef)) {
    freeplaySeasons.push(displaySeasonRef);
  }
  const [freeplayArrays, recentMatches, vorTimeSeriesRaw] = await Promise.all([
    Promise.all(
      freeplaySeasons.map((sn) =>
        repo
          .getFreeplayResults(sn, { all_versions: true })
          .catch(() => [] as FreeplayResultEntry[]),
      ),
    ),
    displaySeasonRef
      ? repo.getSeasonMatches(displaySeasonRef, { limit: 200 })
      : ([] as SeasonMatchSummary[]),
    displaySeasonRef
      ? repo
          .getMyVoRTimeSeries(displaySeasonRef)
          .catch(() => null as VoRTimeSeriesResponse | null)
      : (null as VoRTimeSeriesResponse | null),
  ]);

  // If the dedicated VoR endpoint failed, fetch full match history so the
  // chart fallback (buildLineageDataFromMatches) has complete data.
  let vorTimeSeries = vorTimeSeriesRaw;
  let vorFallbackMatches: SeasonMatchSummary[] = [];
  if (!vorTimeSeries && displaySeasonRef) {
    vorFallbackMatches = await repo.getSeasonMatches(displaySeasonRef, {
      limit: 50000,
    });
  }
  // Merge freeplay results, keeping the best score per policy version ID
  const bestByVersionId = new Map<string, FreeplayResultEntry>();
  for (const arr of freeplayArrays) {
    for (const r of arr) {
      const vid = r.leaderboard.policy.id;
      const existing = bestByVersionId.get(vid);
      if (!existing || r.leaderboard.score > existing.leaderboard.score) {
        bestByVersionId.set(vid, r);
      }
    }
  }
  const freeplayResults = [...bestByVersionId.values()];

  // Build leaderboard: best played version per lineage, sorted by score
  // Filter matches > 0 BEFORE inserting so lineages with only unplayed
  // latest versions fall back to their best played version.
  const bestPlayedByLineage = new Map<string, FreeplayResultEntry>();
  for (const r of freeplayResults) {
    const name = r.leaderboard.policy.name;
    if (!name || r.leaderboard.matches <= 0) continue;
    const existing = bestPlayedByLineage.get(name);
    if (!existing || r.leaderboard.score > existing.leaderboard.score) {
      bestPlayedByLineage.set(name, r);
    }
  }
  const sortedLive = [...bestPlayedByLineage.values()].sort(
    (a, b) => b.leaderboard.score - a.leaderboard.score,
  );
  const leaderboard: LeaderboardEntry[] = sortedLive.map((r, i) => ({
    ...r.leaderboard,
    rank: i + 1,
  }));
  const userMatchArrays = await Promise.all(
    [...userSeasonNames].map((seasonName) =>
      userVersionIds.length > 0
        ? repo.getSeasonMatches(seasonName, {
            limit: 2000,
            policy_version_ids: userVersionIds,
          })
        : ([] as SeasonMatchSummary[]),
    ),
  );
  const seenMatchIds = new Set(recentMatches.map((m) => m.id));
  const enrichedMatches = [...recentMatches];
  for (const m of [...userMatchArrays.flat(), ...vorFallbackMatches]) {
    if (!seenMatchIds.has(m.id)) {
      enrichedMatches.push(m);
      seenMatchIds.add(m.id);
    }
  }

  return {
    repo,
    liveSeasonNames,
    displaySeasonRef,
    freeplayResults,
    leaderboard,
    enrichedMatches,
    userVersionIds,
    vorTimeSeries,
  };
}

type SharedData = Awaited<ReturnType<typeof fetchSharedData>>;

/** Async: fetches enriched data then renders inline header status. */
async function AsyncHeaderStatus({
  heroPolicy,
  dashboard,
  seasons,
  sharedDataPromise,
}: {
  heroPolicy: HeroPolicy;
  dashboard: MyDashboardResponse;
  seasons: SeasonSummary[];
  sharedDataPromise: Promise<SharedData>;
}) {
  const { leaderboard, enrichedMatches } = await sharedDataPromise;

  let status = computeHeaderStatus({
    heroPolicy,
    dashboard,
    seasons,
    leaderboard,
    enrichedMatches,
  });

  if (!status) {
    status = { type: "awaiting" };
  }

  return <HeaderStatusInline status={status} heroPolicy={heroPolicy} />;
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6">
      <div className="bg-border-subtle h-3 w-64 animate-pulse rounded" />
      <div className="bg-border-subtle h-[200px] w-full animate-pulse rounded-lg" />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-2">
          <div className="bg-border-subtle h-4 w-32 animate-pulse rounded" />
          <div className="bg-border-subtle h-3 w-full animate-pulse rounded" />
          <div className="bg-border-subtle h-3 w-5/6 animate-pulse rounded" />
        </div>
        <div className="space-y-2">
          <div className="bg-border-subtle h-4 w-32 animate-pulse rounded" />
          <div className="bg-border-subtle h-3 w-full animate-pulse rounded" />
          <div className="bg-border-subtle h-3 w-5/6 animate-pulse rounded" />
        </div>
      </div>
    </div>
  );
}

function computeHeaderStatus({
  heroPolicy,
  dashboard,
  seasons,
  leaderboard,
  enrichedMatches,
}: {
  heroPolicy: HeroPolicy;
  dashboard: MyDashboardResponse;
  seasons: SeasonSummary[];
  leaderboard: LeaderboardEntry[];
  enrichedMatches: SeasonMatchSummary[];
}): HeaderStatus | null {
  const policyName = heroPolicy.policy_name;
  const policyVersion = heroPolicy.policy_version;
  const latestVersionId = heroPolicy.policy_version_id;

  const seasonByName = new Map(seasons.map((s) => [s.name, s]));
  const liveSeasonNames = new Set(
    seasons.filter((s) => s.status === "in_progress").map((s) => s.name),
  );
  const latestPolicy = dashboard.policies.find(
    (p) => p.policy_name === policyName,
  );
  const findLiveSeasonHref = (seasonName: string) => {
    const season = seasonByName.get(seasonName);
    const mode = seasonMode(season?.tournament_type ?? "freeplay");
    return seasonRoute(seasonName, { mode });
  };

  // Short-circuit: if heroPolicy already carries rank from best_policy, use it
  if (heroPolicy.rank != null && heroPolicy.seasonName && latestPolicy) {
    for (const s of latestPolicy.seasons) {
      if (s.retired || !liveSeasonNames.has(s.season_name)) continue;
      return {
        type: "ranked",
        rank: heroPolicy.rank,
        totalRanked: leaderboard.length || s.total_ranked,
        seasonName: s.season_name,
        poolName: s.pool_name,
        seasonHref: findLiveSeasonHref(s.season_name),
      };
    }
  }

  // Match by policy_version_id (more reliable than name+version)
  const versionMatches = enrichedMatches.filter((m) =>
    m.players.some((p) => p.policy.id === latestVersionId),
  );
  const failedCount = versionMatches.filter(
    (m) => m.status === "failed" || m.status === "error",
  ).length;
  const completedCount = versionMatches.filter(
    (m) => m.status === "completed",
  ).length;

  // 1. Failures first — most important signal
  if (failedCount > 0 && completedCount === 0) {
    return { type: "failing", failedCount };
  }

  // 2. Check leaderboard for exact version rank (only if it has completions)
  if (completedCount > 0 && leaderboard.length > 0) {
    const entry = leaderboard.find(
      (e) => e.policy.name === policyName && e.policy.version === policyVersion,
    );
    if (entry && latestPolicy) {
      for (const s of latestPolicy.seasons) {
        if (s.retired || !liveSeasonNames.has(s.season_name)) continue;
        return {
          type: "ranked",
          rank: entry.rank,
          totalRanked: leaderboard.length,
          seasonName: s.season_name,
          poolName: s.pool_name,
          seasonHref: findLiveSeasonHref(s.season_name),
        };
      }
    }
  }

  // 3. Fall back to previous version's rank (new upload or not in leaderboard yet)
  if (leaderboard.length > 0 && latestPolicy) {
    const prevEntry = leaderboard
      .filter(
        (e) =>
          e.policy.name === policyName &&
          e.policy.version != null &&
          e.policy.version < (policyVersion ?? 0),
      )
      .reduce<LeaderboardEntry | null>(
        (best, e) =>
          !best || (e.policy.version ?? 0) > (best.policy.version ?? 0)
            ? e
            : best,
        null,
      );
    if (prevEntry && prevEntry.policy.version != null) {
      for (const s of latestPolicy.seasons) {
        if (s.retired || !liveSeasonNames.has(s.season_name)) continue;
        return {
          type: "previous",
          rank: prevEntry.rank,
          seasonName: s.season_name,
          poolName: s.pool_name,
          seasonHref: findLiveSeasonHref(s.season_name),
          prevVersion: prevEntry.policy.version,
        };
      }
    }
  }

  // 4. No leaderboard data — awaiting if no completions
  if (completedCount === 0) {
    return { type: "awaiting" };
  }

  return null;
}

/** Async server component — does Phase 3 data fetching, then renders. */
async function EnrichedDashboard({
  dashboard,
  homeSummary,
  seasons,
  sharedDataPromise,
}: {
  dashboard: MyDashboardResponse;
  homeSummary: MyHomeSummary;
  seasons: SeasonSummary[];
  sharedDataPromise: Promise<SharedData>;
}) {
  const bestPolicy = homeSummary.best_policy;
  const latestUploadedPolicy = homeSummary.latest_uploaded_policy;
  const {
    repo,
    liveSeasonNames,
    displaySeasonRef,
    freeplayResults,
    leaderboard,
    enrichedMatches,
    vorTimeSeries,
  } = await sharedDataPromise;

  // Phase 3: top player match history (unique to dashboard)
  const topPlayerName =
    leaderboard.length > 0 ? leaderboard[0].policy.name : null;
  const topPlayerVersionIds =
    topPlayerName && displaySeasonRef
      ? freeplayResults
          .filter((r) => r.leaderboard.policy.name === topPlayerName)
          .map((r) => r.leaderboard.policy.id)
      : [];
  const topPlayerMatches =
    topPlayerVersionIds.length > 0 && displaySeasonRef
      ? await repo.getSeasonMatches(displaySeasonRef, {
          limit: 500,
          policy_version_ids: topPlayerVersionIds,
        })
      : ([] as SeasonMatchSummary[]);

  // Merge top player matches into enrichedMatches (cross-season, for table)
  const seenIds = new Set(enrichedMatches.map((m) => m.id));
  const allMatches = [...enrichedMatches];
  for (const m of topPlayerMatches) {
    if (!seenIds.has(m.id)) {
      allMatches.push(m);
      seenIds.add(m.id);
    }
  }
  allMatches.sort((a, b) => a.created_at.localeCompare(b.created_at));

  // Prefer best-ranked policy name so the lineages table highlights
  // the competitively relevant policy, not just the latest upload.
  const heroPolicyName =
    bestPolicy?.policy_name ?? latestUploadedPolicy?.policy_name ?? undefined;

  const heroBestVersion =
    bestPolicy?.policy_name != null && bestPolicy.policy_version != null
      ? {
          policyName: bestPolicy.policy_name,
          version: bestPolicy.policy_version,
        }
      : null;

  return (
    <MyDashboardContent
      dashboard={dashboard}
      leaderboard={leaderboard}
      enrichedMatches={allMatches}
      freeplayResults={freeplayResults}
      liveSeasonNames={liveSeasonNames}
      latestPolicyName={heroPolicyName}
      heroBestVersion={heroBestVersion}
      vorTimeSeries={vorTimeSeries ?? undefined}
    />
  );
}

export default async function HomePage() {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) {
    throw new Error("Expected authenticated Softmax Dashboard user");
  }

  const repo = await getRepo();
  // Phase 1: core data
  const [currentUser, seasons, dashboard, homeSummary] = await Promise.all([
    loadUserById(userId),
    repo.getSeasons(),
    repo.getMyDashboard(),
    repo.getMyHomeSummary(),
  ]);

  if (dashboard.policies.length > 0) {
    const firstName = getFirstName(currentUser?.name ?? session.user?.name);
    const latestUploadedPolicy = homeSummary.latest_uploaded_policy;
    // Prefer the best-ranked policy for the headline. A #1 rank
    // is more newsworthy than a freshly uploaded policy awaiting matches.
    const bestPolicy = homeSummary.best_policy;
    const heroPolicy: HeroPolicy | null = bestPolicy
      ? {
          policy_name: bestPolicy.policy_name,
          policy_version: bestPolicy.policy_version,
          policy_version_id: bestPolicy.policy_version_id,
          rank: bestPolicy.rank,
          seasonName: bestPolicy.season_name,
        }
      : latestUploadedPolicy;
    const sharedDataPromise = fetchSharedData(dashboard, homeSummary, seasons);

    return (
      <StandardPageLayout>
        <h1 className="text-foreground max-w-4xl font-serif text-[1.65rem] leading-[1.15] font-semibold md:text-[2.1rem]">
          Hi{" "}
          <span className="text-ink-navy dark:text-ink-navy">{firstName}</span>.{" "}
          {heroPolicy ? (
            <>
              Your current policy{" "}
              <Link
                href={buildPolicyDetailHref(heroPolicy.policy_name, {
                  version: heroPolicy.policy_version,
                })}
                className="ink-link"
              >
                {formatPolicyName(
                  heroPolicy.policy_name,
                  heroPolicy.policy_version,
                )}
              </Link>
              <Suspense fallback={<>.</>}>
                <AsyncHeaderStatus
                  heroPolicy={heroPolicy}
                  dashboard={dashboard}
                  seasons={seasons}
                  sharedDataPromise={sharedDataPromise}
                />
              </Suspense>
            </>
          ) : (
            <>
              You have{" "}
              <Link href={myPoliciesRoute()} className="ink-link">
                {homeSummary.owned_policy_count}
              </Link>{" "}
              {homeSummary.owned_policy_count === 1 ? "policy" : "policies"}.
              {dashboard.stats.seasons_entered > 0
                ? " Matches are running — check back for rankings."
                : " Submit to a season to start competing."}
            </>
          )}
        </h1>
        <Suspense fallback={<DashboardSkeleton />}>
          <EnrichedDashboard
            dashboard={dashboard}
            homeSummary={homeSummary}
            seasons={seasons}
            sharedDataPromise={sharedDataPromise}
          />
        </Suspense>
      </StandardPageLayout>
    );
  }
  const firstName = getFirstName(currentUser?.name ?? session.user?.name);
  const hasSubmission = homeSummary.has_submission;
  const ownedPolicyCount = homeSummary.owned_policy_count;
  const bestPolicy = homeSummary.best_policy;
  const latestUploadedPolicy = homeSummary.latest_uploaded_policy;
  const visibleSeasons = seasons.filter((season) => season.public);
  const seasonByName = new Map(seasons.map((season) => [season.name, season]));
  const currentSeasonName =
    homeSummary.current_season_name ??
    visibleSeasons.find((season) => season.is_default)?.name ??
    visibleSeasons[0]?.name ??
    null;
  const currentSeason =
    (currentSeasonName ? seasonByName.get(currentSeasonName) : null) ?? null;
  const bestPolicyView = bestPolicy
    ? (() => {
        const tournamentType =
          seasonByName.get(bestPolicy.season_name)?.tournament_type ??
          "freeplay";
        const mode = seasonMode(tournamentType);
        const seasonHref = seasonRoute(bestPolicy.season_ref, { mode });
        return {
          title: bestPolicy.canonical
            ? bestPolicy.season_display_name
            : `${bestPolicy.season_display_name} v${bestPolicy.season_version}`,
          seasonHref,
          rankHref:
            tournamentType === "team"
              ? seasonLeaderboardRoute(bestPolicy.season_ref, { mode })
              : seasonHref,
        };
      })()
    : null;
  const starterUploadCommand = `cogames upload --policy "class=cogames.policy.starter_agent.StarterPolicy" --name "$USER.my-first-policy"${currentSeason ? ` --season "${currentSeason.name}"` : ""}`;

  const currentSeasonMatches = currentSeason
    ? await repo.getSeasonMatches(currentSeason.name, { limit: 24 })
    : [];

  const recentEntries = homeSummary.recent_current_season_entries ?? [];
  const recentMatches = [...currentSeasonMatches]
    .sort((left, right) => right.created_at.localeCompare(left.created_at))
    .slice(0, 4);
  const recentEvents = [
    ...recentEntries.map((entry) => {
      return {
        id: `entry-${entry.policy_version_id}`,
        type: "entry" as const,
        timestamp: entry.entered_at,
        href: buildPolicyDetailHref(entry.policy_name, {
          version: entry.policy_version,
        }),
        content: (
          <>
            <div className="text-foreground text-sm leading-tight font-medium break-words">
              {formatPolicyName(entry.policy_name, entry.policy_version)}
            </div>
            <div className="text-foreground-muted mt-0.5 text-sm leading-tight">
              entered {currentSeason?.display_name}
            </div>
          </>
        ),
      };
    }),
    ...recentMatches.map((match) => ({
      id: `match-${match.id}`,
      type: "match" as const,
      timestamp: match.created_at,
      href: currentSeason
        ? seasonLeaderboardRoute(currentSeason.name, {
            mode: seasonMode(currentSeason.tournament_type),
          })
        : tournamentRoute(),
      content: (
        <>
          <div className="text-foreground text-sm leading-tight font-medium break-words">
            {match.players
              .map((player) =>
                formatPolicyName(player.policy.name, player.policy.version),
              )
              .join(" vs ")}
          </div>
          <div className="text-foreground-muted mt-0.5 text-sm leading-tight">
            {match.status === "completed" ? "played" : "started"} in{" "}
            {match.pool_name}
          </div>
        </>
      ),
    })),
  ].sort((left, right) => right.timestamp.localeCompare(left.timestamp));

  return (
    <StandardPageLayout>
      <div className="bg-background -mx-6 -my-6 px-6 py-6">
        <div className="space-y-8">
          <h1 className="text-foreground max-w-6xl font-serif text-[1.65rem] leading-[1] font-semibold md:text-[2.1rem]">
            Hi{" "}
            <Link href="/observatory/account" className="ink-link">
              {firstName}
            </Link>
            .{" "}
            {ownedPolicyCount === 0 ? (
              <>
                You have no policies. Get started using the{" "}
                <ScrollAnchorLink href="#get-started" className="ink-link">
                  instructions
                </ScrollAnchorLink>{" "}
                below.
              </>
            ) : (
              <>
                You have{" "}
                <Link href={myPoliciesRoute()} className="ink-link">
                  {ownedPolicyCount}
                </Link>{" "}
                {ownedPolicyCount === 1 ? "policy" : "policies"}.{" "}
                {bestPolicy && bestPolicyView ? (
                  <>
                    Your highest-ranked policy is{" "}
                    <Link
                      href={buildPolicyDetailHref(bestPolicy.policy_name, {
                        version: bestPolicy.policy_version,
                      })}
                      className="ink-link"
                    >
                      {formatPolicyName(
                        bestPolicy.policy_name,
                        bestPolicy.policy_version,
                      )}
                    </Link>
                    , which ranks{" "}
                    <Link
                      href={bestPolicyView.rankHref}
                      title={bestPolicyView.title}
                      className="ink-link"
                    >
                      #{bestPolicy.rank}
                    </Link>{" "}
                    in{" "}
                    <Link
                      href={bestPolicyView.seasonHref}
                      className="ink-link"
                      title={bestPolicyView.title}
                    >
                      {bestPolicyView.title}
                    </Link>
                    .
                  </>
                ) : null}
                {latestUploadedPolicy ? (
                  <>
                    {" "}
                    You last uploaded{" "}
                    <Link
                      href={buildPolicyDetailHref(
                        latestUploadedPolicy.policy_name,
                        {
                          version: latestUploadedPolicy.policy_version,
                        },
                      )}
                      className="ink-link"
                    >
                      {formatPolicyName(
                        latestUploadedPolicy.policy_name,
                        latestUploadedPolicy.policy_version,
                      )}
                    </Link>{" "}
                    {formatRelativeTimeLong(latestUploadedPolicy.created_at)}.
                  </>
                ) : null}
              </>
            )}
          </h1>
          <div className="grid gap-8 md:grid-cols-[minmax(0,1fr)_20rem] md:items-start xl:grid-cols-[minmax(0,1fr)_24rem]">
            <div className="space-y-6">
              <InkSection
                numeral="I."
                title="Get Started"
                id="get-started"
                defaultOpen={!hasSubmission}
              >
                <section className="p-0">
                  <div className="space-y-3">
                    <GetStartedCard
                      icon={<AgentSquiggleIcon />}
                      title="With an AI coding agent"
                      accentColor="var(--ink-terracotta)"
                    >
                      <div className="space-y-4">
                        <p className="text-foreground m-0 text-sm">
                          If you are using Codex, Cursor, OpenClaw, or another
                          coding agent, just tell it:
                        </p>
                        <div className="pt-2">
                          <AgentPromptCard />
                        </div>
                      </div>
                    </GetStartedCard>

                    <GetStartedCard
                      icon={<HumanSquiggleIcon />}
                      title="As a human, manually"
                      accentColor="var(--ink-sage)"
                    >
                      <div className="space-y-3">
                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            1. Install CLI
                          </p>
                          <PromptCopyCard text={INSTALL_COMMAND} />
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            2. Login with CLI
                          </p>
                          <PromptCopyCard text="cogames auth login" />
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            3. Submit a policy
                          </p>
                          <PromptCopyCard text={starterUploadCommand} />
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            4. Check the{" "}
                            <Link
                              href={
                                currentSeason
                                  ? seasonLeaderboardRoute(currentSeason.name, {
                                      mode: seasonMode(
                                        currentSeason.tournament_type,
                                      ),
                                    })
                                  : tournamentRoute()
                              }
                              className="ink-link"
                            >
                              leaderboard
                            </Link>
                            .
                          </p>
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            5. Read the{" "}
                            <Link
                              href={README_URL}
                              target="_blank"
                              rel="noreferrer"
                              className="ink-link"
                            >
                              README
                            </Link>
                            .
                          </p>
                        </div>
                      </div>
                    </GetStartedCard>
                  </div>
                </section>
              </InkSection>

              <InkSection numeral="II." title="How It Works">
                <ol className="text-foreground-muted m-0 list-none space-y-2 p-0 text-sm leading-relaxed">
                  <li className="flex gap-2.5">
                    <span className="text-foreground font-serif font-bold">
                      1.
                    </span>
                    <span>
                      <span className="text-foreground font-semibold">
                        Submit policies to a season.
                      </span>{" "}
                      Seasons have multiple stages — policies that do well
                      advance.
                    </span>
                  </li>
                  <li className="flex gap-2.5">
                    <span className="text-foreground font-serif font-bold">
                      2.
                    </span>
                    <span>
                      <span className="text-foreground font-semibold">
                        Policies play matches.
                      </span>{" "}
                      Tested with different teammate combinations and opponents.
                    </span>
                  </li>
                  <li className="flex gap-2.5">
                    <span className="text-foreground font-serif font-bold">
                      3.
                    </span>
                    <span>
                      <span className="text-foreground font-semibold">
                        Ranked by policy&apos;s contribution to team.
                      </span>{" "}
                      Value over Replacement measures how much a policy improves
                      its team compared to the average.
                    </span>
                  </li>
                </ol>
              </InkSection>
            </div>

            <aside className="md:sticky md:top-5">
              <InkSection numeral="III." title="Recent Events">
                {currentSeason ? (
                  <section className="p-0">
                    <div className="space-y-3">
                      {recentEvents.map((event) => (
                        <Link
                          key={event.id}
                          href={event.href}
                          className={`${homeCardClassName} block px-4 py-2.5 no-underline transition-transform duration-150 hover:-translate-y-px`}
                          style={homeCardShadowStyle}
                        >
                          <div className="flex min-w-0 gap-3">
                            <div
                              className={
                                event.type === "entry"
                                  ? "bg-ink-terracotta mt-1 size-2 shrink-0 rounded-full shadow-[0_1px_4px_rgba(179,110,78,0.35)]"
                                  : "bg-ink-sage mt-1 size-2 shrink-0 rounded-full shadow-[0_1px_4px_rgba(110,128,80,0.35)]"
                              }
                            />
                            <div className="min-w-0 flex-1">
                              <div className="mb-0.5 flex items-baseline justify-between gap-3">
                                <div className="text-foreground-muted text-[11px] font-medium tracking-[0.12em] uppercase">
                                  {event.type === "entry"
                                    ? "New Policy"
                                    : "Recent Match"}
                                </div>
                                <div className="text-foreground-muted shrink-0 text-[11px] tracking-[0.04em] uppercase">
                                  {formatRelativeTime(event.timestamp)}
                                </div>
                              </div>
                              {event.content}
                            </div>
                          </div>
                        </Link>
                      ))}
                    </div>
                  </section>
                ) : (
                  <section
                    className={`${homeCardClassName} border-border border p-5`}
                  >
                    <p className="text-foreground-muted text-sm">
                      Recent season activity will show up here once a public
                      season is available.
                    </p>
                  </section>
                )}
              </InkSection>
            </aside>
          </div>
        </div>
      </div>
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "Home | Softmax Dashboard",
};
