import { Suspense } from "react";

import { auth } from "@/lib/auth";
import { Card } from "@observatory/components/Card";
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
  matchPage,
}: {
  seasonName: string;
  allVersions: boolean;
  poolNames: string[];
  policyVersionIds: string[];
  matchPage: number;
}) {
  const [repo, session] = await Promise.all([getRepo(), auth()]);
  const [results, policies, matches, season] = await Promise.all([
    repo.getFreeplayResults(seasonName, {
      ...(allVersions ? { all_versions: true } : {}),
    }),
    repo.getSeasonPolicies(seasonName),
    repo.getSeasonMatches(seasonName, {
      limit: MATCHES_PAGE_SIZE,
      offset: matchPage * MATCHES_PAGE_SIZE,
      pool_names: poolNames.length > 0 ? poolNames : undefined,
      policy_version_ids:
        policyVersionIds.length > 0 ? policyVersionIds : undefined,
    }),
    repo.getSeason(seasonName),
  ]);
  const userId = session?.user?.id ?? null;

  const myPolicies = userId
    ? results.filter((r) => r.freeplay.user_id === userId)
    : [];
  const otherPolicies = userId
    ? results.filter((r) => r.freeplay.user_id !== userId)
    : results;

  const existingPolicyVersionIds = new Set(
    results.map((r) => r.leaderboard.policy.id),
  );

  const availablePoolNames = season?.pools.map((p) => p.name) ?? [];

  return (
    <>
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
          policyVersionIds={policyVersionIds}
          availablePoolNames={availablePoolNames}
          matchPage={matchPage}
          pageSize={MATCHES_PAGE_SIZE}
        />
      </Card>
      <FreeplaySubmitCard
        seasonName={seasonName}
        existingPolicyVersionIds={existingPolicyVersionIds}
      />
    </>
  );
}

export function FreeplayResults({
  seasonName,
  allVersions,
  poolNames,
  policyVersionIds,
  matchPage,
}: {
  seasonName: string;
  allVersions: boolean;
  poolNames: string[];
  policyVersionIds: string[];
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
        matchPage={matchPage}
      />
    </Suspense>
  );
}
