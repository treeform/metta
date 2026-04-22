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
  matchRoute,
  policyVersionRoute,
  seasonRoute,
} from "@observatory/lib/routes";
import { formatRelativeTime } from "@observatory/utils/datetime";
import { formatVoRShort as formatVoR } from "@observatory/utils/formatVoR";

import { MatchStatusBadge } from "./MatchStatusBadge";

function CompactMatchRow({ match }: { match: SeasonMatchSummary }) {
  // Pick first player as "main" (in the future, could be user's policy)
  const mainPlayer = match.players[0];
  const opponents = match.players.slice(1);
  const mainScore = mainPlayer?.score;
  const scoreColor =
    mainScore != null && mainScore > 0
      ? "text-ink-sage"
      : mainScore != null && mainScore < 0
        ? "text-ink-terracotta"
        : "text-foreground-muted";

  return (
    <div className="border-border flex items-center gap-2 border-b py-1.5 text-sm last:border-b-0">
      <span className="text-foreground-muted w-16 shrink-0 text-xs">
        {formatRelativeTime(match.created_at)}
      </span>
      <span className="font-medium">
        {mainPlayer?.policy.name ?? "?"}:v{mainPlayer?.policy.version ?? "?"}
      </span>
      <span className={`text-xs font-bold ${scoreColor}`}>
        {mainScore != null
          ? mainScore > 0
            ? "W"
            : mainScore < 0
              ? "L"
              : "D"
          : ""}
      </span>
      <span className={`font-mono text-xs ${scoreColor}`}>
        {mainScore != null ? formatVoR(mainScore) : "—"}
      </span>
      {opponents.length > 0 && (
        <>
          <span className="text-foreground-muted text-xs">vs</span>
          <span className="text-foreground-muted min-w-0 truncate text-xs">
            {opponents.slice(0, 2).map((o, i) => (
              <span key={i}>
                {i > 0 && ", "}
                {o.policy.name ?? "?"}:v{o.policy.version ?? "?"}
                {o.score != null && ` ${formatVoR(o.score)}`}
              </span>
            ))}
            {opponents.length > 2 && ` and ${opponents.length - 2} others`}
          </span>
        </>
      )}
      <span className="ml-auto flex shrink-0 items-center gap-2">
        {match.status === "completed" && match.episode_id ? (
          <>
            <StyledLink
              href={matchRoute(match.id)}
              theme="muted"
              className="text-xs"
            >
              Match
            </StyledLink>
            <StyledLink
              href={episodeRoute(match.episode_id)}
              theme="muted"
              className="text-xs"
            >
              Results
            </StyledLink>
          </>
        ) : match.status === "failed" ? (
          <Link href={matchRoute(match.id)}>
            <MatchStatusBadge status={match.status} />
          </Link>
        ) : (
          <MatchStatusBadge status={match.status} />
        )}
      </span>
    </div>
  );
}

export function MatchesTable({
  matches,
  compact = false,
  showTournament = false,
  showPool = false,
  renderPool,
}: {
  matches: SeasonMatchSummary[];
  compact?: boolean;
  showTournament?: boolean;
  showPool?: boolean;
  renderPool?: (match: SeasonMatchSummary) => React.ReactNode;
}) {
  if (compact) {
    return (
      <div>
        {matches.map((match) => (
          <CompactMatchRow key={match.id} match={match} />
        ))}
      </div>
    );
  }

  return (
    <Table theme="ink">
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
                  className="bg-ink-sage/10 text-ink-sage hover:bg-ink-sage/20 rounded px-2 py-1 text-xs font-medium transition-colors"
                >
                  Results
                </Link>
              ) : match.status === "failed" ? (
                <div className="space-y-1">
                  <div className="flex items-center gap-1.5">
                    <Link href={matchRoute(match.id)}>
                      <MatchStatusBadge status={match.status} />
                    </Link>
                    {match.error_type && (
                      <span className="bg-ink-terracotta/10 text-ink-terracotta rounded px-1.5 py-0.5 text-[10px] font-medium">
                        {match.error_type}
                      </span>
                    )}
                  </div>
                  {match.error && (
                    <p
                      className="text-ink-terracotta max-w-48 truncate text-[11px]"
                      title={match.error}
                    >
                      {match.error}
                    </p>
                  )}
                </div>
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
                  <span
                    key={i}
                    className={
                      p.score != null
                        ? p.score > 0
                          ? "text-ink-sage"
                          : p.score < 0
                            ? "text-ink-terracotta"
                            : ""
                        : ""
                    }
                  >
                    {p.score != null
                      ? `${p.score > 0 ? "W" : p.score < 0 ? "L" : "D"} ${p.score > 0 ? "+" : ""}${p.score.toFixed(1)}`
                      : "\u2014"}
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
