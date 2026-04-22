import { Card } from "@observatory/components/Card";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { MatchStatusBadge } from "@observatory/components/MatchStatusBadge";
import { getRepo } from "@observatory/lib/repo/server";
import {
  matchesRoute,
  policyVersionRoute,
  seasonRoute,
} from "@observatory/lib/routes";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { MatchLogs } from "./MatchLogs";

export default async function MatchDetailPage(props: {
  params: Promise<{ matchId: string }>;
}) {
  const { matchId } = await props.params;
  const repo = await getRepo();
  const match = await repo.getMatch(matchId);

  const isFailed = match.status === "failed";
  const firstPolicyVersionId = match.players[0]?.policy.id;

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
            Match
          </p>
          <p className="text-foreground-muted font-mono text-xs">{match.id}</p>
          <div className="text-foreground-muted flex flex-wrap items-center gap-3 text-sm">
            <MatchStatusBadge status={match.status} />
            <StyledLink href={seasonRoute(match.season_name)}>
              {match.season_name}
            </StyledLink>
            <span>{match.pool_name}</span>
            <span>{formatRelativeTime(match.created_at)}</span>
          </div>
        </div>
        <StyledLink
          href={matchesRoute(match.season_name, {})}
          theme="muted"
          className="text-sm"
        >
          &larr; Back to matches
        </StyledLink>
      </div>

      {isFailed && match.error && (
        <Card>
          <div className="border-ink-terracotta/20 bg-ink-terracotta/5 rounded border p-4">
            <div className="mb-1 flex items-center gap-2">
              <p className="text-ink-terracotta text-xs font-semibold uppercase">
                Error
              </p>
              {match.error_type && (
                <span className="bg-ink-terracotta/10 text-ink-terracotta rounded px-1.5 py-0.5 text-[10px] font-medium">
                  {match.error_type}
                </span>
              )}
            </div>
            <pre className="text-foreground text-xs break-all whitespace-pre-wrap">
              {match.error}
            </pre>
          </div>
        </Card>
      )}

      <Card title="Players">
        <Table theme="ink">
          <TableHeader>
            <TH>Policy</TH>
            <TH className="w-20 text-right">Agents</TH>
            <TH className="w-24 text-right">Score</TH>
          </TableHeader>
          <TableBody>
            {match.players.map((p, i) => (
              <TR key={i}>
                <TD>
                  <StyledLink href={policyVersionRoute(p.policy.id)}>
                    {p.policy.name ?? p.policy.id.slice(0, 8)}
                  </StyledLink>
                  {p.policy.version != null && (
                    <span className="text-foreground-muted ml-1">
                      v{p.policy.version}
                    </span>
                  )}
                </TD>
                <TD className="text-right font-mono text-xs">{p.num_agents}</TD>
                <TD
                  className={`text-right font-mono text-xs ${
                    p.score != null
                      ? p.score > 0
                        ? "text-ink-sage"
                        : p.score < 0
                          ? "text-ink-terracotta"
                          : ""
                      : ""
                  }`}
                >
                  {p.score != null ? p.score.toFixed(1) : "\u2014"}
                </TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      </Card>

      {isFailed && match.job_id && firstPolicyVersionId && (
        <MatchLogs matchId={matchId} policyVersionId={firstPolicyVersionId} />
      )}
    </div>
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ matchId: string }>;
}) {
  const { matchId } = await params;
  return {
    title: `Match ${matchId.slice(0, 8)} | Observatory`,
  };
}
