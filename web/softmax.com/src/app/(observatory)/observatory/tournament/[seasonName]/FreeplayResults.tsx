import { Suspense } from "react";

import { auth } from "@/lib/auth";
import { Card } from "@observatory/components/Card";
import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import { Spinner } from "@observatory/components/Spinner";
import { getRepo } from "@observatory/lib/repo/server";

import { FreeplayResultCards } from "./FreeplayResultCards";
import { FreeplaySubmitCard } from "./FreeplaySubmitCard";
import { MatchesContent } from "./matches/MatchesContent";

const MATCHES_PAGE_SIZE = 50;

async function FreeplayResultsInner({
  seasonName,
  allVersions,
  poolNames,
  policyVersionIds,
  playerFilter,
  matchPage,
}: {
  seasonName: string;
  allVersions: boolean;
  poolNames: string[];
  policyVersionIds: string[];
  playerFilter: string | null;
  matchPage: number;
}) {
  const [repo, session] = await Promise.all([getRepo(), auth()]);
  const results = await repo.getFreeplayResults(seasonName, {
    ...(allVersions ? { all_versions: true } : {}),
  });
  const userId = session?.user?.id ?? null;

  const myPolicies = userId
    ? results.filter((r) => r.freeplay.user_id === userId)
    : [];
  const otherPolicies = userId
    ? results.filter((r) => r.freeplay.user_id !== userId)
    : results;

  // Compute effective match filter:
  // - explicit IDs in URL → use those
  // - player_filter=all → no filter (show all matches)
  // - neither set → default to user's policy IDs
  const myPolicyVersionIds = myPolicies.map((r) => r.leaderboard.policy.id);
  const effectiveMatchFilter =
    policyVersionIds.length > 0
      ? policyVersionIds
      : playerFilter === "all"
        ? []
        : myPolicyVersionIds;

  const [policies, matches, season] = await Promise.all([
    repo.getSeasonPolicies(seasonName),
    repo.getSeasonMatches(seasonName, {
      limit: MATCHES_PAGE_SIZE,
      offset: matchPage * MATCHES_PAGE_SIZE,
      pool_names: poolNames.length > 0 ? poolNames : undefined,
      policy_version_ids:
        effectiveMatchFilter.length > 0 ? effectiveMatchFilter : undefined,
    }),
    repo.getSeason(seasonName),
  ]);

  const existingPolicyVersionIds = new Set(
    results.map((r) => r.leaderboard.policy.id),
  );

  const availablePoolNames = season?.pools.map((p) => p.name) ?? [];

  return (
    <>
      <FreeplaySubmitCard
        seasonName={seasonName}
        existingPolicyVersionIds={existingPolicyVersionIds}
      />
      <CopyCodeBlock
        label="Submit a new version from Claude Code"
        code='cogames upload --policy "class=your.PolicyClass" --name "$USER.my-policy"'
      />
      <Card>
        <FreeplayResultCards
          seasonName={seasonName}
          myPolicies={myPolicies}
          otherPolicies={otherPolicies}
          allVersions={allVersions}
        />
      </Card>
      <Card>
        <MatchesContent
          seasonName={seasonName}
          mode="freeplay"
          policies={policies}
          matches={matches}
          poolNames={poolNames}
          policyVersionIds={effectiveMatchFilter}
          defaultPolicyVersionIds={myPolicyVersionIds}
          availablePoolNames={availablePoolNames}
          matchPage={matchPage}
          pageSize={MATCHES_PAGE_SIZE}
        />
      </Card>
    </>
  );
}

export function FreeplayResults({
  seasonName,
  allVersions,
  poolNames,
  policyVersionIds,
  playerFilter,
  matchPage,
}: {
  seasonName: string;
  allVersions: boolean;
  poolNames: string[];
  policyVersionIds: string[];
  playerFilter: string | null;
  matchPage: number;
}) {
  return (
    <Suspense
      fallback={
        <Card>
          <div className="grid min-h-80 place-items-center">
            <Spinner size="lg" />
          </div>
        </Card>
      }
    >
      <FreeplayResultsInner
        seasonName={seasonName}
        allVersions={allVersions}
        poolNames={poolNames}
        policyVersionIds={policyVersionIds}
        playerFilter={playerFilter}
        matchPage={matchPage}
      />
    </Suspense>
  );
}
