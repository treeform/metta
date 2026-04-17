import { Metadata } from "next";
import { Suspense } from "react";

import { Card } from "@observatory/components/Card";
import { CopyableUri } from "@observatory/components/CopyableUri";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { LineageTimeline } from "@observatory/components/LineageTimeline";
import { LinkButton } from "@observatory/components/LinkButton";
import { MatchesTable } from "@observatory/components/MatchesTable";
import { Spinner } from "@observatory/components/Spinner";
import { UserDisplay } from "@observatory/components/UserDisplay";
import type { SeasonMatchSummary, PolicyRanking } from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import { policyRoute } from "@observatory/lib/routes";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";

import { MatchHistoryFade } from "./MatchHistoryFade";
import { PolicyVersionScoreChart } from "./PolicyVersionScoreChart";

function PolicyMatchHistoryCard({
  matches,
}: {
  matches: SeasonMatchSummary[];
}) {
  if (matches.length === 0) {
    return (
      <Card title="Match History">
        <p className="text-foreground-muted text-sm">No matches found.</p>
      </Card>
    );
  }

  const VISIBLE = 10;
  const hasMore = matches.length > VISIBLE;

  return (
    <Card title="Match History">
      <MatchHistoryFade
        matches={matches}
        visibleCount={VISIBLE}
        hasMore={hasMore}
      />
    </Card>
  );
}

async function PolicyOverviewContent({ policyId }: { policyId: string }) {
  const repo = await getRepo();

  const policyVersionsResponse = await repo.getVersionsForPolicy(policyId, {
    limit: 500,
  });
  const versions = policyVersionsResponse.entries;
  if (versions.length === 0) return null;

  const policyName = versions[0]?.name ?? "Unknown Policy";
  const latestVersion = versions[0];

  // Fetch matches, version scores, and memberships in parallel
  const [matches, versionScores, versionMemberships, latestRankings] =
    await Promise.all([
      repo.getCrossSeasonMatches(latestVersion.id, { limit: 50 }),
      repo.getPolicyVersionScores(policyId),
      repo.getLineageVersionMemberships(policyId),
      repo.getPolicyRankings(latestVersion.id),
    ]);

  const seasonLeaderboard =
    latestRankings.length > 0
      ? await repo.getSeasonLeaderboard(latestRankings[0].season_name)
      : [];
  const totalRanked = seasonLeaderboard.length;

  return (
    <>
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
            Lineage Overview
          </p>
          <h1 className="text-foreground font-serif text-2xl font-semibold">
            {policyName}
          </h1>
          <div className="text-foreground-muted flex flex-wrap gap-3 text-sm">
            {latestVersion?.user_id && (
              <span>
                by{" "}
                <UserDisplay
                  user={latestVersion.user}
                  userId={latestVersion.user_id}
                />
              </span>
            )}
            <span>
              {versions.length} {versions.length !== 1 ? "policies" : "policy"}
            </span>
            {latestVersion.policy_created_at && (
              <span title={formatDate(latestVersion.policy_created_at)}>
                Created {formatRelativeTime(latestVersion.policy_created_at)}
              </span>
            )}
          </div>
        </div>
        <LinkButton
          href={policyRoute({ policyName: latestVersion.name })}
          theme="tertiary"
        >
          ← Lineage details
        </LinkButton>
      </div>

      {latestVersion.name && (
        <CopyableUri uri={`metta://policy/${latestVersion.name}`} />
      )}

      <div className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-2">
        <div className="min-h-0">
          <LineageTimeline
            versions={versions}
            versionScores={versionScores}
            versionMemberships={versionMemberships}
            latestVersionRankings={latestRankings}
            totalRanked={totalRanked}
          />
        </div>
        <Card title="VoR by Version">
          <PolicyVersionScoreChart
            scores={versionScores}
            communityScores={seasonLeaderboard.map((e) => e.score)}
          />
        </Card>
      </div>

      <PolicyMatchHistoryCard matches={matches} />
    </>
  );
}

type OverviewPageProps = {
  params: Promise<{ policyId: string }>;
};

export default function PolicyOverviewPage({ params }: OverviewPageProps) {
  return (
    <StandardPageLayout>
      <Suspense
        fallback={
          <div className="grid min-h-80 place-items-center">
            <Spinner size="lg" />
          </div>
        }
      >
        <PolicyOverviewContentWrapper paramsPromise={params} />
      </Suspense>
    </StandardPageLayout>
  );
}

async function PolicyOverviewContentWrapper({
  paramsPromise,
}: {
  paramsPromise: Promise<{ policyId: string }>;
}) {
  const { policyId } = await paramsPromise;
  return <PolicyOverviewContent policyId={policyId} />;
}

export async function generateMetadata({
  params,
}: OverviewPageProps): Promise<Metadata> {
  const { policyId } = await params;
  const repo = await getRepo();
  const policyVersionsResponse = await repo.getVersionsForPolicy(policyId, {
    limit: 1,
  });
  const policyName =
    policyVersionsResponse.entries[0]?.name ?? "Unknown Policy";
  return {
    title: `${policyName} Lineage | Observatory`,
  };
}
