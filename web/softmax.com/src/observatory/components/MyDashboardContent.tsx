import { Card } from "@observatory/components/Card";
import { CopyableUri } from "@observatory/components/CopyableUri";
import { QuickStatsBar } from "@observatory/components/QuickStatsBar";
import { RecentMatchesCard } from "@observatory/components/RecentMatchesCard";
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
  MyDashboardResponse,
  MyPolicySeason,
  MyPolicySummary,
} from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import { policyOverviewRoute, seasonRoute } from "@observatory/lib/routes";
import {
  categorizeSeason,
  SEASON_CATEGORY_LABELS,
  SEASON_CATEGORY_ORDER,
  type SeasonCategory,
} from "@observatory/lib/tournament/categorize";

function bestSeason(seasons: MyPolicySeason[]): MyPolicySeason | null {
  let best: MyPolicySeason | null = null;
  for (const s of seasons) {
    if (
      s.rank != null &&
      (best == null || best.rank == null || s.rank < best.rank)
    ) {
      best = s;
    }
  }
  return best;
}

function MyPoliciesCard({ policies }: { policies: MyPolicySummary[] }) {
  if (policies.length === 0) {
    return (
      <Card title="My Lineages">
        <p className="text-foreground-muted text-sm">
          No lineages submitted yet.
        </p>
      </Card>
    );
  }

  return (
    <Card title="My Lineages">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TH>Lineage</TH>
            <TH>Policy</TH>
            <TH>Tournaments</TH>
            <TH>Best Rank</TH>
          </TableHeader>
          <TableBody>
            {policies.map((p) => {
              const best = bestSeason(p.seasons);
              return (
                <TR key={p.policy_id}>
                  <TD>
                    <StyledLink
                      href={policyOverviewRoute(p.policy_id)}
                      className="font-medium"
                    >
                      {p.policy_name}
                    </StyledLink>
                  </TD>
                  <TD>v{p.latest_version}</TD>
                  <TD>{p.seasons.length}</TD>
                  <TD>
                    {best?.rank != null ? (
                      <span>
                        #{best.rank}/{best.total_ranked}{" "}
                        <span className="text-foreground-muted text-xs">
                          in {best.season_name}
                        </span>
                      </span>
                    ) : (
                      <span className="text-foreground-muted">{"\u2014"}</span>
                    )}
                  </TD>
                </TR>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </Card>
  );
}

function TournamentParticipationCard({
  policies,
}: {
  policies: MyPolicySummary[];
}) {
  const byCat: Record<
    SeasonCategory,
    { policy: MyPolicySummary; season: MyPolicySeason }[]
  > = {
    competitive: [],
    freeplay: [],
    practice: [],
  };

  for (const p of policies) {
    for (const s of p.seasons) {
      const cat = categorizeSeason(s.season_name);
      byCat[cat].push({ policy: p, season: s });
    }
  }

  const hasAny = Object.values(byCat).some((arr) => arr.length > 0);
  if (!hasAny) {
    return (
      <Card title="Tournament Participation">
        <p className="text-foreground-muted text-sm">
          Not participating in any seasons.
        </p>
      </Card>
    );
  }

  return (
    <Card title="Tournament Participation">
      <div className="space-y-6">
        {SEASON_CATEGORY_ORDER.map((cat) => {
          const entries = byCat[cat];
          if (entries.length === 0) return null;
          return (
            <div key={cat}>
              <h3 className="text-foreground-muted mb-2 text-xs font-semibold tracking-wide uppercase">
                {SEASON_CATEGORY_LABELS[cat]}
              </h3>
              <div className="space-y-2">
                {entries.map(({ policy, season }) => (
                  <div
                    key={`${policy.policy_id}-${season.season_name}`}
                    className="text-foreground flex items-center justify-between text-sm"
                  >
                    <div>
                      <StyledLink
                        href={seasonRoute(season.season_name)}
                        className="font-medium"
                      >
                        {season.season_name}
                      </StyledLink>
                      <span className="text-foreground-muted ml-2 text-xs">
                        {policy.policy_name} v{policy.latest_version}
                      </span>
                      {season.retired && (
                        <span className="text-foreground-muted ml-1 text-xs italic">
                          (retired)
                        </span>
                      )}
                    </div>
                    <div className="text-foreground-muted text-xs">
                      {season.rank != null
                        ? `Rank #${season.rank}/${season.total_ranked}`
                        : "Unranked"}
                      {" \u00b7 "}
                      {season.match_count} match
                      {season.match_count !== 1 ? "es" : ""}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

function GettingStartedSection() {
  return (
    <details className="group">
      <summary className="text-foreground-muted flex cursor-pointer list-none items-center gap-2 text-sm font-medium select-none [&::-webkit-details-marker]:hidden">
        <span className="text-xs transition-transform group-open:rotate-90">
          {"\u25B6"}
        </span>
        Getting Started & How It Works
      </summary>
      <div className="mt-4 space-y-6">
        <Card title="Getting Started">
          <div className="space-y-3 text-sm">
            <p className="text-foreground-muted">
              Submit a policy using the cogames CLI:
            </p>
            <CopyableUri uri="pip install cogames" width="full" />
            <CopyableUri uri="cogames login" width="full" />
            <CopyableUri
              uri='cogames upload --policy "class=cogames.policy.starter_agent.StarterPolicy" --name "$USER.my-first-policy"'
              width="full"
            />
          </div>
        </Card>
        <Card title="How It Works">
          <ol className="text-foreground list-inside list-decimal space-y-2 text-sm">
            <li>
              <span className="font-medium">
                Players submit policies to a season.
              </span>{" "}
              <span className="text-foreground-muted">
                Policies that do well enough in each stage advance to the next
                one.
              </span>
            </li>
            <li>
              <span className="font-medium">
                Policies play matches with each other.
              </span>{" "}
              <span className="text-foreground-muted">
                Policies are tested with different teammate combinations and
                opponents.
              </span>
            </li>
            <li>
              <span className="font-medium">
                Policies are ranked by team performance.
              </span>{" "}
              <span className="text-foreground-muted">
                Ranked by how much they improve their team (Value over
                Replacement).
              </span>
            </li>
          </ol>
        </Card>
      </div>
    </details>
  );
}

export async function MyDashboardContent({
  dashboard: dashboardProp,
}: {
  dashboard?: MyDashboardResponse;
} = {}) {
  const dashboard = dashboardProp ?? (await (await getRepo()).getMyDashboard());

  return (
    <>
      <QuickStatsBar stats={dashboard.stats} />
      <div className="grid gap-6 lg:grid-cols-2">
        <MyPoliciesCard policies={dashboard.policies} />
        <RecentMatchesCard matches={dashboard.recent_matches} />
      </div>
      <TournamentParticipationCard policies={dashboard.policies} />
      <GettingStartedSection />
    </>
  );
}
