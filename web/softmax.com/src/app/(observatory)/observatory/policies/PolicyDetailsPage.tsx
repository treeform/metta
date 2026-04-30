import { notFound, redirect } from "next/navigation";
import { Suspense } from "react";

import { auth } from "@/lib/auth";
import { ActionableInsight } from "@observatory/components/ActionableInsight";
import { CopyableUri } from "@observatory/components/CopyableUri";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { LinkButton } from "@observatory/components/LinkButton";
import { Spinner } from "@observatory/components/Spinner";
import { UserDisplay } from "@observatory/components/UserDisplay";
import type { MyPolicySummary, SeasonMatchSummary } from "@observatory/lib/api";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { deriveInsight } from "@observatory/lib/insights";
import type { PolicyVersionRow, Repo } from "@observatory/lib/repo";
import { getObservatoryViewer, getRepo } from "@observatory/lib/repo/server";
import {
  policyOverviewRoute,
  policyRoute,
  profileRoute,
} from "@observatory/lib/routes";
import {
  getPlayerStages,
  getSeasonStageContext,
  getStageLeaderboard,
} from "@observatory/lib/tournament/api";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";

import { PolicyVersionSelector } from "./[policyId]/PolicyDetailSelectors";
import { PolicySeasonPerformanceCard } from "./PolicySeasonPerformanceCard";
import { PolicyVersionJobsCard } from "./versions/[policyVersionId]/PolicyVersionJobsCard";
import { PolicyVersionTournamentMembershipsCard } from "./versions/[policyVersionId]/PolicyVersionTournamentMembershipsCard";

function parsePolicyIdentifier(identifier: string): {
  name: string;
  version: number | null;
} {
  if (!identifier.includes(":")) {
    return { name: identifier, version: null };
  }
  const [name, versionPart] = identifier.split(/:(?=v?\d+$)/);
  if (!name || !versionPart) {
    return { name: identifier, version: null };
  }
  const versionText = versionPart.startsWith("v")
    ? versionPart.slice(1)
    : versionPart;
  return /^\d+$/.test(versionText)
    ? { name, version: Number(versionText) }
    : { name: identifier, version: null };
}

function formatPolicyIdentifier(policyName: string, version?: number | null) {
  const encodedName = encodeURIComponent(policyName);
  return version ? `${encodedName}:v${version}` : encodedName;
}

function isUuidLike(value: string) {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

async function loadPolicyVersions(
  repo: Repo,
  identifier: string,
): Promise<PolicyVersionRow[]> {
  const parsedIdentifier = parsePolicyIdentifier(identifier);
  const response = isUuidLike(identifier)
    ? await repo.getVersionsForPolicy(identifier, { limit: 200 })
    : await repo.getPolicyVersions({
        name_exact: parsedIdentifier.name,
        limit: 200,
      });
  return [...response.entries].sort(
    (left, right) => right.version - left.version,
  );
}

async function loadAccessibleSeasonsForVersion(
  repo: Repo,
  seasons: Awaited<ReturnType<Repo["getSeasons"]>>,
  policyVersionId: string,
) {
  const seasonMemberships = await Promise.all(
    seasons.map(async (season) => {
      const policies = await repo.getSeasonPolicies(season.name);
      return {
        season,
        containsVersion: policies.some(
          (entry) => entry.policy.id === policyVersionId,
        ),
      };
    }),
  );

  return seasonMemberships
    .filter((entry) => entry.containsVersion)
    .map((entry) => entry.season);
}

async function loadSeasonPerformanceDetail(
  repo: Repo,
  selectedVersion: PolicyVersionRow,
  seasonName: string,
) {
  const stageContext = await getSeasonStageContext(repo, seasonName);
  const playerStages = getPlayerStages(
    stageContext.stages,
    stageContext.progress,
  );
  const stageRows = await Promise.all(
    playerStages.map(async (stage) => {
      const flowStage = stageContext.progress?.stage_flow.find(
        (entry) => entry.input_pool === stage.name,
      );
      const leaderboard = await getStageLeaderboard(
        repo,
        seasonName,
        stage.name,
        flowStage?.kind ?? null,
        stageContext.scorePoliciesPool,
      );

      if (leaderboard.kind === "policy") {
        const entry = leaderboard.rows.find(
          (row) => row.policy.id === selectedVersion.id,
        );
        const totalRanked = leaderboard.rows.length;
        const allMatchCounts = leaderboard.rows
          .map((r) => r.matches ?? 0)
          .sort((a, b) => a - b);
        const medianMatches =
          allMatchCounts.length > 0
            ? allMatchCounts[Math.floor(allMatchCounts.length / 2)]
            : 0;
        return {
          label: flowStage?.description || stage.name,
          poolName: stage.name,
          rank: entry?.rank ?? null,
          score: entry?.score ?? null,
          matches: entry?.matches ?? null,
          totalRanked,
          medianMatches,
        };
      }

      if (leaderboard.kind === "score-policies") {
        const entry = leaderboard.rows.find(
          (row) => row.policy.id === selectedVersion.id,
        );
        const totalRanked = leaderboard.rows.length;
        const allMatchCounts = leaderboard.rows
          .map((r) => r.team_appearances ?? 0)
          .sort((a, b) => a - b);
        const medianMatches =
          allMatchCounts.length > 0
            ? allMatchCounts[Math.floor(allMatchCounts.length / 2)]
            : 0;
        return {
          label: flowStage?.description || stage.name,
          poolName: stage.name,
          rank: entry?.rank ?? null,
          score: entry?.placement_score ?? null,
          matches: entry?.team_appearances ?? null,
          totalRanked,
          medianMatches,
        };
      }

      return {
        label: flowStage?.description || stage.name,
        poolName: stage.name,
        rank: null,
        score: null,
        matches: null,
        totalRanked: 0,
        medianMatches: 0,
      };
    }),
  );

  return {
    mode: stageContext.teamSeason ? "tournament" : "freeplay",
    stageRows,
  };
}

function canonicalPolicyHref(
  selectedVersion: PolicyVersionRow,
  latestVersion: PolicyVersionRow,
) {
  return policyRoute({
    policyName: selectedVersion.name,
    version:
      selectedVersion.version === latestVersion.version
        ? null
        : selectedVersion.version,
  });
}

export default async function PolicyDetailsPage({
  params,
  searchParams: rawSearchParams,
}: {
  params: Promise<{ policyId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { policyId } = await params;
  const incomingSearchParams = await rawSearchParams;
  const hasLegacySeasonParam = incomingSearchParams.season !== undefined;
  const identifier = decodeURIComponent(policyId);
  const parsedIdentifier = parsePolicyIdentifier(identifier);
  const repo = await getRepo();
  const [userInfo, policyVersions, seasons] = await Promise.all([
    getObservatoryViewer(),
    loadPolicyVersions(repo, identifier),
    repo.getSeasons(),
  ]);

  if (policyVersions.length === 0) {
    return (
      <StandardPageLayout>
        <div className="space-y-4">
          <div className="text-foreground text-2xl font-semibold">Policy</div>
          <div className="text-foreground-muted text-sm">
            No versions found for this policy.
          </div>
        </div>
      </StandardPageLayout>
    );
  }

  const latestVersion = policyVersions[0];
  const selectedVersion =
    parsedIdentifier.version !== null
      ? policyVersions.find(
          (version) => version.version === parsedIdentifier.version,
        )
      : latestVersion;

  if (!selectedVersion) {
    notFound();
  }

  const canonicalIdentifier = formatPolicyIdentifier(
    selectedVersion.name,
    selectedVersion.version === latestVersion.version
      ? null
      : selectedVersion.version,
  );
  if (
    isUuidLike(identifier) ||
    hasLegacySeasonParam ||
    identifier !== canonicalIdentifier
  ) {
    redirect(canonicalPolicyHref(selectedVersion, latestVersion));
  }

  const isSoftmaxTeamMember = userInfo.is_softmax_team_member;
  const [accessibleSeasonsForVersion, crossSeasonMatches] = await Promise.all([
    loadAccessibleSeasonsForVersion(repo, seasons, selectedVersion.id),
    repo.getCrossSeasonMatches(selectedVersion.id, { limit: 50 }),
  ]);
  const seasonOptions = accessibleSeasonsForVersion
    .map((season) => ({
      value: season.name,
      label: season.display_name,
    }))
    .sort((left, right) => left.label.localeCompare(right.label));
  const seasonDetails = Object.fromEntries(
    await Promise.all(
      accessibleSeasonsForVersion.map(async (season) => [
        season.name,
        await loadSeasonPerformanceDetail(repo, selectedVersion, season.name),
      ]),
    ),
  );
  const submissionSeasonOptions = seasons
    .map((season) => ({
      value: season.name,
      label: season.display_name,
    }))
    .sort((left, right) => left.label.localeCompare(right.label));

  // Construct insight data
  const policySummary: MyPolicySummary = {
    policy_id: selectedVersion.policy_id,
    policy_name: selectedVersion.name ?? "Unknown",
    latest_version: selectedVersion.version ?? 0,
    latest_version_id: selectedVersion.id,
    version_count: policyVersions.length,
    created_at: selectedVersion.created_at,
    seasons: [], // deriveInsight uses match data primarily, not seasons
  };

  const insight = deriveInsight({
    policies: [policySummary],
    enrichedMatches: crossSeasonMatches,
  });

  const profileHref = profileRoute({ policyVersionId: selectedVersion.id });
  const session = await auth();
  const canSubmit =
    isSoftmaxTeamMember || session?.user?.id === selectedVersion.user_id;
  const policyCreatedAt = policyVersions.at(-1)?.policy_created_at ?? null;
  const policyDisplay = formatPolicyVersion(
    selectedVersion,
    selectedVersion.id,
  );

  return (
    <StandardPageLayout>
      <ServerDebugDrain />
      <div className="space-y-10">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 flex-wrap items-center gap-3">
              <h1 className="text-foreground m-0 font-serif text-2xl leading-tight font-semibold">
                {policyDisplay}
              </h1>
              <div className="max-w-36 min-w-28">
                <PolicyVersionSelector
                  versions={policyVersions.map((version) => ({
                    value: version.id,
                    label: `v${version.version}`,
                    href: canonicalPolicyHref(version, latestVersion),
                  }))}
                  selectedVersionId={selectedVersion.id}
                />
              </div>
            </div>
            <div className="flex shrink-0 gap-2">
              <LinkButton
                href={policyOverviewRoute(selectedVersion.policy_id)}
                theme="secondary"
              >
                Overview
              </LinkButton>
              {isSoftmaxTeamMember ? (
                <LinkButton href={profileHref} theme="secondary">
                  <span className="whitespace-nowrap">
                    View Experimental Profile
                  </span>
                </LinkButton>
              ) : null}
            </div>
          </div>
          <div className="space-y-1.5 text-sm">
            <div className="text-foreground-muted flex flex-wrap gap-x-3 gap-y-1">
              {policyCreatedAt && (
                <span title={formatDate(policyCreatedAt)}>
                  Policy created: {formatRelativeTime(policyCreatedAt)}
                </span>
              )}
              <span title={formatDate(selectedVersion.created_at)}>
                Version created:{" "}
                {formatRelativeTime(selectedVersion.created_at)}
              </span>
              <span className="text-foreground-muted">
                User:{" "}
                <span className="text-foreground-muted">
                  <UserDisplay
                    user={selectedVersion.user}
                    userId={selectedVersion.user_id}
                  />
                </span>
              </span>
            </div>
            <div className="text-foreground-muted flex flex-wrap gap-x-4 gap-y-1.5">
              <div className="flex min-w-0 items-baseline gap-1">
                <span>Policy ID:</span>
                <span className="text-foreground-muted min-w-0 text-xs break-all">
                  {selectedVersion.policy_id}
                </span>
              </div>
              <div className="flex min-w-0 items-baseline gap-1">
                <span>Policy Version ID:</span>
                <span className="text-foreground-muted min-w-0 text-xs break-all">
                  {selectedVersion.id}
                </span>
              </div>
            </div>
          </div>
          <CopyableUri
            uri={`metta://policy/${selectedVersion.name}:v${selectedVersion.version}`}
          />
        </div>

        {insight && <ActionableInsight insight={insight} />}

        {crossSeasonMatches.length > 0 && (
          <div className="text-foreground-muted text-xs">
            <span className="text-foreground font-medium">
              {
                crossSeasonMatches.filter((m) => m.status === "completed")
                  .length
              }
            </span>{" "}
            completed matches
            {crossSeasonMatches[0] && (
              <>
                {" "}
                · Last match{" "}
                {formatRelativeTime(crossSeasonMatches[0].created_at)}
              </>
            )}
          </div>
        )}

        <PolicySeasonPerformanceCard
          policyVersionId={selectedVersion.id}
          initialSelectedSeasonName={seasonOptions[0]?.value ?? null}
          initialAccessibleSeasonNames={seasonOptions.map(
            (season) => season.value,
          )}
          initialSeasonOptions={seasonOptions}
          submissionSeasonOptions={submissionSeasonOptions}
          seasonDetails={seasonDetails}
          canSubmit={canSubmit}
        />

        {isSoftmaxTeamMember ? (
          <>
            <Suspense fallback={<Spinner />}>
              <PolicyVersionTournamentMembershipsCard
                policyVersionId={selectedVersion.id}
              />
            </Suspense>

            <Suspense fallback={<Spinner />}>
              <PolicyVersionJobsCard
                policyVersionId={selectedVersion.id}
                searchParams={rawSearchParams}
              />
            </Suspense>
          </>
        ) : null}
      </div>
    </StandardPageLayout>
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ policyId: string }>;
}) {
  const { policyId } = await params;
  const repo = await getRepo();
  const identifier = decodeURIComponent(policyId);
  const policyVersions = await loadPolicyVersions(repo, identifier);
  const policyName = policyVersions[0]?.name ?? "Policy";
  return {
    title: `${policyName} | Observatory`,
  };
}
