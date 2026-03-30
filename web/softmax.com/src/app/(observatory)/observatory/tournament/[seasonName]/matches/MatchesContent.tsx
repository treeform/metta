import { PaginatedControls } from "@observatory/components/PaginatedControls";
import { StyledLink } from "@observatory/components/StyledLink";
import type { PolicySummary, SeasonMatchSummary } from "@observatory/lib/api";
import { matchesRoute } from "@observatory/lib/routes";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";

import { MatchesTable } from "../MatchesTable";
import { formatPolicyDisplay } from "../utils";
import { MatchFilters } from "./MatchFilters";

export function MatchesContent({
  seasonName,
  mode,
  policies,
  matches,
  poolNames,
  policyVersionIds,
  availablePoolNames,
  stage,
  matchPage,
  pageSize,
  emptyMessage,
}: {
  seasonName: string;
  mode: SeasonTabMode;
  policies: PolicySummary[];
  matches: SeasonMatchSummary[];
  poolNames?: string[];
  policyVersionIds: string[];
  availablePoolNames?: string[];
  stage?: string;
  matchPage: number;
  pageSize: number;
  emptyMessage?: string;
}) {
  return (
    <div>
      <MatchFilters policies={policies} poolNames={availablePoolNames} />
      {matches.length === 0 ? (
        <div className="text-foreground-muted py-4">
          {emptyMessage ?? "No matches"}
        </div>
      ) : (
        <MatchesTable
          matches={matches}
          showPool
          renderPool={(match) => (
            <StyledLink
              href={matchesRoute(seasonName, {
                stage: stage || undefined,
                pool_names: [match.pool_name],
                policy_version_ids: policyVersionIds,
                match_page: 0,
                mode,
              })}
              theme="muted"
            >
              {match.pool_name}
            </StyledLink>
          )}
          renderPlayerLink={(p, i) => (
            <StyledLink
              key={i}
              href={matchesRoute(seasonName, {
                stage: stage || undefined,
                pool_names: poolNames,
                policy_version_ids: [p.policy.id],
                match_page: 0,
                mode,
              })}
              theme="muted"
              className="font-mono text-xs"
            >
              {formatPolicyDisplay(p)}
            </StyledLink>
          )}
        />
      )}
      {matches.length > 0 && (
        <PaginatedControls
          paramName="match_page"
          isLastPage={matches.length < pageSize}
        />
      )}
    </div>
  );
}
