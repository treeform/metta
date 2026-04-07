import { Metadata } from "next";
import { Suspense } from "react";

import { Card } from "@observatory/components/Card";
import { CopyableUri } from "@observatory/components/CopyableUri";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { LinkButton } from "@observatory/components/LinkButton";
import { MatchesTable } from "@observatory/components/MatchesTable";
import { Spinner } from "@observatory/components/Spinner";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { UserDisplay } from "@observatory/components/UserDisplay";
import type {
  PolicyRanking,
  PolicyVersionScore,
  SeasonMatchSummary,
} from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import {
  policyRoute,
  policyVersionRoute,
  seasonRoute,
} from "@observatory/lib/routes";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";

import { PolicyVersionScoreChart } from "./PolicyVersionScoreChart";

function PolicyRankingsCard({ rankings }: { rankings: PolicyRanking[] }) {
  if (rankings.length === 0) {
    return (
      <Card title="Rankings">
        <p className="text-foreground-muted text-sm">
          This policy is not ranked in any active seasons.
        </p>
      </Card>
    );
  }

  return (
    <Card title="Rankings">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TH>Season</TH>
            <TH>Pool</TH>
            <TH>Rank</TH>
            <TH>Score</TH>
            <TH>Matches</TH>
          </TableHeader>
          <TableBody>
            {rankings.map((r) => (
              <TR key={`${r.season_name}-${r.pool_name}`}>
                <TD>
                  <StyledLink
                    href={seasonRoute(r.season_name)}
                    className="font-medium"
                  >
                    {r.season_name}
                  </StyledLink>
                </TD>
                <TD>{r.pool_name}</TD>
                <TD>#{r.rank}</TD>
                <TD>{r.score.toFixed(1)}</TD>
                <TD>{r.match_count}</TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      </div>
    </Card>
  );
}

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

  return (
    <Card title="Match History">
      <div className="overflow-x-auto">
        <MatchesTable matches={matches} showTournament showPool />
      </div>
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

  // Fetch rankings, matches, version scores, and memberships in parallel
  const [rankings, matches, versionScores, versionMemberships] =
    await Promise.all([
      repo.getPolicyRankings(latestVersion.id),
      repo.getCrossSeasonMatches(latestVersion.id, { limit: 50 }),
      repo.getPolicyVersionScores(policyId),
      repo.getLineageVersionMemberships(policyId),
    ]);

  return (
    <>
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
            Lineage Overview
          </p>
          <h1 className="text-foreground text-2xl font-semibold">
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

      <PolicyRankingsCard rankings={rankings} />

      <Card title="Score vs Policy">
        <PolicyVersionScoreChart scores={versionScores} />
      </Card>

      <PolicyMatchHistoryCard matches={matches} />

      <Card title="Policies">
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TH>Policy</TH>
              <TH>Created</TH>
              <TH>Tournaments</TH>
            </TableHeader>
            <TableBody>
              {versions.map((v) => {
                const seasonNames = versionMemberships[v.id] ?? [];
                return (
                  <TR key={v.id}>
                    <TD>
                      <StyledLink
                        href={policyVersionRoute(v.id)}
                        className="font-medium"
                      >
                        v{v.version}
                        {v.id === latestVersion.id && (
                          <span className="text-foreground-muted ml-1 text-xs font-normal">
                            (latest)
                          </span>
                        )}
                      </StyledLink>
                    </TD>
                    <TD title={formatDate(v.created_at)}>
                      {formatRelativeTime(v.created_at)}
                    </TD>
                    <TD>
                      {seasonNames.length > 0 ? (
                        <span className="text-foreground-muted text-xs">
                          {seasonNames.join(", ")}
                        </span>
                      ) : (
                        <span className="text-foreground-muted text-xs">
                          not submitted
                        </span>
                      )}
                    </TD>
                  </TR>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </Card>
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
