import { Metadata } from "next";
import { Suspense } from "react";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { QuickStatsBar } from "@observatory/components/QuickStatsBar";
import { RecentMatchesCard } from "@observatory/components/RecentMatchesCard";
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
import type { MyPolicySummary, SeasonSummary } from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import { policyOverviewRoute, seasonRoute } from "@observatory/lib/routes";

type LineageEntry = {
  policyId: string;
  policyName: string;
  latestVersion: number;
  rank: number | null;
  totalRanked: number;
};

type TournamentRow = {
  seasonName: string;
  displayName: string;
  active: boolean;
  lineages: LineageEntry[];
};

function TournamentsCard({
  allSeasons,
  policies,
}: {
  allSeasons: SeasonSummary[];
  policies: MyPolicySummary[];
}) {
  // Build a map of season_name → lineages submitted, keeping best rank per lineage per season
  const lineagesBySeason = new Map<string, LineageEntry[]>();
  for (const p of policies) {
    for (const s of p.seasons) {
      if (!lineagesBySeason.has(s.season_name)) {
        lineagesBySeason.set(s.season_name, []);
      }
      const list = lineagesBySeason.get(s.season_name)!;
      const existing = list.find((l) => l.policyId === p.policy_id);
      if (!existing) {
        list.push({
          policyId: p.policy_id,
          policyName: p.policy_name,
          latestVersion: p.latest_version,
          rank: s.rank ?? null,
          totalRanked: s.total_ranked,
        });
      } else if (
        s.rank != null &&
        (existing.rank == null || s.rank < existing.rank)
      ) {
        existing.rank = s.rank;
        existing.totalRanked = s.total_ranked;
      }
    }
  }

  const sortLineages = (lineages: LineageEntry[]) =>
    [...lineages].sort((a, b) => {
      if (a.rank == null && b.rank == null) return 0;
      if (a.rank == null) return 1;
      if (b.rank == null) return -1;
      return a.rank - b.rank;
    });

  // Build rows for all seasons
  const rows: TournamentRow[] = allSeasons.map((s) => ({
    seasonName: s.name,
    displayName: s.display_name || s.name,
    active: s.canonical,
    lineages: sortLineages(lineagesBySeason.get(s.name) ?? []),
  }));

  // Also include seasons the user is in but that aren't in allSeasons
  for (const [seasonName, lineages] of lineagesBySeason) {
    if (!rows.some((r) => r.seasonName === seasonName)) {
      rows.push({
        seasonName,
        displayName: seasonName,
        active: false,
        lineages: sortLineages(lineages),
      });
    }
  }

  // Sort: active first, then by name
  rows.sort((a, b) => {
    if (a.active !== b.active) return a.active ? -1 : 1;
    return a.seasonName.localeCompare(b.seasonName);
  });

  return (
    <Card title="Tournaments">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TH>Tournament</TH>
            <TH>Lineage</TH>
            <TH>Rank</TH>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TR key={row.seasonName}>
                <TD>
                  <div className="flex items-center gap-2">
                    <StyledLink
                      href={seasonRoute(row.seasonName)}
                      className="font-medium"
                    >
                      {row.displayName}
                    </StyledLink>
                    {row.active && (
                      <span className="rounded bg-green-100 px-1.5 py-0.5 text-[10px] font-medium text-green-800 dark:bg-green-900/30 dark:text-green-400">
                        active
                      </span>
                    )}
                  </div>
                </TD>
                <TD>
                  {row.lineages.length > 0 ? (
                    <div className="space-y-0.5">
                      {row.lineages.map((l) => (
                        <div key={l.policyId}>
                          <StyledLink
                            href={policyOverviewRoute(l.policyId)}
                            className="text-sm"
                          >
                            {l.policyName}
                          </StyledLink>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="text-foreground-muted text-xs italic">
                      not entered
                    </span>
                  )}
                </TD>
                <TD>
                  {row.lineages.length > 0 ? (
                    <div className="space-y-0.5">
                      {row.lineages.map((l) => (
                        <div key={l.policyId} className="text-sm">
                          {l.rank != null ? (
                            <span>
                              #{l.rank}
                              <span className="text-foreground-muted">
                                /{l.totalRanked}
                              </span>
                            </span>
                          ) : (
                            <span className="text-foreground-muted">
                              {"\u2014"}
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="text-foreground-muted">{"\u2014"}</span>
                  )}
                </TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      </div>
    </Card>
  );
}

async function UserContent({ userId }: { userId: string }) {
  const repo = await getRepo();
  const [dashboard, allSeasons] = await Promise.all([
    repo.getPlayerProfile(userId),
    repo.getSeasons(),
  ]);

  return (
    <>
      <QuickStatsBar stats={dashboard.stats} />
      <TournamentsCard allSeasons={allSeasons} policies={dashboard.policies} />
      <RecentMatchesCard matches={dashboard.recent_matches} />
    </>
  );
}

type UserPageProps = {
  params: Promise<{ userId: string }>;
};

export default function UserPage({ params }: UserPageProps) {
  return (
    <StandardPageLayout>
      <Suspense
        fallback={
          <div className="grid min-h-80 place-items-center">
            <Spinner size="lg" />
          </div>
        }
      >
        <UserContentWrapper paramsPromise={params} />
      </Suspense>
    </StandardPageLayout>
  );
}

async function UserContentWrapper({
  paramsPromise,
}: {
  paramsPromise: Promise<{ userId: string }>;
}) {
  const { userId } = await paramsPromise;
  const decodedUserId = decodeURIComponent(userId);
  return (
    <>
      <div className="space-y-1">
        <p className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
          User
        </p>
        <h1 className="text-foreground text-2xl font-semibold">
          {decodedUserId}
        </h1>
      </div>
      <UserContent userId={decodedUserId} />
    </>
  );
}

export async function generateMetadata({
  params,
}: UserPageProps): Promise<Metadata> {
  const { userId } = await params;
  return {
    title: `${decodeURIComponent(userId)} | Observatory`,
  };
}
