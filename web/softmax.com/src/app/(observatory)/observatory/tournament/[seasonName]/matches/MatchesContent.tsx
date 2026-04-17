import { MatchesTable } from "@observatory/components/MatchesTable";
import { PaginatedControls } from "@observatory/components/PaginatedControls";
import { StyledLink } from "@observatory/components/StyledLink";
import type { PolicySummary, SeasonMatchSummary } from "@observatory/lib/api";
import { matchesRoute } from "@observatory/lib/routes";
import type { SeasonTabMode } from "@observatory/lib/tournament/tabMode";

import { ActiveFilterChips } from "./ActiveFilterChips";
import { MatchFilters } from "./MatchFilters";

export function MatchesContent({
  seasonName,
  mode,
  policies,
  matches,
  poolNames,
  policyVersionIds,
  defaultPolicyVersionIds,
  availablePoolNames,
  stage,
  matchPage,
  pageSize,
  emptyMessage,
  compact = true,
}: {
  seasonName: string;
  mode: SeasonTabMode;
  policies: PolicySummary[];
  matches: SeasonMatchSummary[];
  poolNames?: string[];
  policyVersionIds: string[];
  defaultPolicyVersionIds?: string[];
  availablePoolNames?: string[];
  stage?: string;
  matchPage: number;
  pageSize: number;
  emptyMessage?: string;
  compact?: boolean;
}) {
  // Build a name lookup for chips
  const policyNameById = new Map<string, string>();
  for (const p of policies) {
    const label = p.policy.name
      ? `${p.policy.name}:v${p.policy.version}`
      : p.policy.id.slice(0, 8);
    policyNameById.set(p.policy.id, label);
  }

  return (
    <div>
      {matches.length > 0 && (
        <p className="text-foreground-muted mb-2 text-sm font-medium tracking-wide">
          {matches.length} matches
          {(() => {
            if (policyVersionIds.length === 0) return null;
            const pvSet = new Set(policyVersionIds);
            const completed = matches.filter((m) => m.status === "completed");
            if (completed.length === 0) return null;
            const wins = completed.filter((m) => {
              const userPlayer = m.players.find((p) => pvSet.has(p.policy.id));
              return userPlayer?.score != null && userPlayer.score > 0;
            }).length;
            const winRate = Math.round((wins / completed.length) * 100);
            return <> · Win rate: {winRate}%</>;
          })()}
        </p>
      )}
      <ActiveFilterChips
        activePolicyVersionIds={policyVersionIds}
        defaultPolicyVersionIds={defaultPolicyVersionIds}
        policyNameById={policyNameById}
      />
      <MatchFilters
        policies={policies}
        poolNames={availablePoolNames}
        defaultPolicyVersionIds={defaultPolicyVersionIds}
      />
      {matches.length === 0 ? (
        <div className="text-foreground-muted py-4">
          {emptyMessage ?? "No matches"}
        </div>
      ) : (
        <MatchesTable
          matches={matches}
          compact={compact}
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
