import Link from "next/link";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { SeasonMatchSummary } from "@observatory/lib/api";
import { episodeRoute, policyVersionRoute } from "@observatory/lib/routes";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { MatchStatusBadge } from "./MatchStatusBadge";
import { formatPolicyDisplay } from "./utils";

export function MatchesTable({
  matches,
  showPool = false,
  renderPool,
  renderPlayerLink,
}: {
  matches: SeasonMatchSummary[];
  showPool?: boolean;
  renderPool?: (match: SeasonMatchSummary) => React.ReactNode;
  renderPlayerLink?: (
    player: SeasonMatchSummary["players"][number],
    index: number,
  ) => React.ReactNode;
}) {
  return (
    <Table>
      <TableHeader>
        <TH className="w-24">Created</TH>
        <TH className="w-20">Status</TH>
        {showPool && <TH className="w-24">Pool</TH>}
        <TH className="text-right">Players</TH>
        <TH className="w-16">Agents</TH>
        <TH className="w-20">Score</TH>
      </TableHeader>
      <TableBody>
        {matches.map((match) => (
          <TR key={match.id}>
            <TD className="text-foreground-muted text-sm">
              {formatRelativeTime(match.created_at)}
            </TD>
            <TD>
              <div className="flex justify-between gap-1">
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
              </div>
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
            <TD className="text-right">
              <div className="flex flex-col items-end gap-1">
                {match.players.map((p, i) =>
                  renderPlayerLink ? (
                    renderPlayerLink(p, i)
                  ) : (
                    <Link
                      key={i}
                      href={policyVersionRoute(p.policy.id)}
                      className="font-mono text-xs text-blue-500 hover:underline"
                    >
                      {formatPolicyDisplay(p)}
                    </Link>
                  ),
                )}
              </div>
            </TD>
            <TD>
              <div className="flex flex-col gap-1 font-mono text-xs">
                {match.players.map((p, i) => (
                  <span key={i}>{p.num_agents}</span>
                ))}
              </div>
            </TD>
            <TD>
              <div className="flex flex-col gap-1 font-mono text-xs">
                {match.players.map((p, i) => (
                  <span key={i}>
                    {p.score !== null ? p.score.toPrecision(3) : "-"}
                  </span>
                ))}
              </div>
            </TD>
          </TR>
        ))}
      </TableBody>
    </Table>
  );
}
