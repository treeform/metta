import Link from "next/link";

import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { SeasonMatchSummary } from "@observatory/lib/api";
import {
  episodeRoute,
  policyVersionRoute,
  seasonRoute,
} from "@observatory/lib/routes";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { MatchStatusBadge } from "./MatchStatusBadge";

export function MatchesTable({
  matches,
  showTournament = false,
  showPool = false,
  renderPool,
}: {
  matches: SeasonMatchSummary[];
  showTournament?: boolean;
  showPool?: boolean;
  renderPool?: (match: SeasonMatchSummary) => React.ReactNode;
}) {
  return (
    <Table>
      <TableHeader>
        {showTournament && <TH>Tournament</TH>}
        <TH className="w-20">Status</TH>
        {showPool && <TH className="w-24">Pool</TH>}
        <TH>Players</TH>
        <TH className="w-20">Score</TH>
        <TH className="w-24">Date</TH>
      </TableHeader>
      <TableBody>
        {matches.map((match) => (
          <TR key={match.id}>
            {showTournament && (
              <TD>
                <StyledLink href={seasonRoute(match.season_name)}>
                  {match.season_name}
                </StyledLink>
              </TD>
            )}
            <TD>
              {match.status === "completed" && match.episode_id ? (
                <Link
                  href={episodeRoute(match.episode_id)}
                  className="rounded bg-green-100 px-2 py-1 text-xs font-medium text-green-800 transition-colors hover:bg-green-200 dark:bg-green-900/30 dark:text-green-400 dark:hover:bg-green-900/50"
                >
                  Results
                </Link>
              ) : (
                <MatchStatusBadge status={match.status} />
              )}
            </TD>
            {showPool && (
              <TD>
                {renderPool ? (
                  renderPool(match)
                ) : (
                  <span className="text-foreground-muted">
                    {match.pool_name}
                  </span>
                )}
              </TD>
            )}
            <TD>
              <div className="flex flex-col gap-1">
                {match.players.map((p, i) => (
                  <div key={i} className="text-xs">
                    <StyledLink href={policyVersionRoute(p.policy.id)}>
                      {p.policy.name ?? p.policy.id.slice(0, 8)}
                    </StyledLink>
                    {p.policy.version != null && (
                      <span className="text-foreground-muted ml-1">
                        v{p.policy.version}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </TD>
            <TD>
              <div className="flex flex-col gap-1 font-mono text-xs">
                {match.players.map((p, i) => (
                  <span key={i}>
                    {p.score !== null ? p.score.toPrecision(3) : "\u2014"}
                  </span>
                ))}
              </div>
            </TD>
            <TD className="text-foreground-muted text-sm">
              {formatRelativeTime(match.created_at)}
            </TD>
          </TR>
        ))}
      </TableBody>
    </Table>
  );
}
