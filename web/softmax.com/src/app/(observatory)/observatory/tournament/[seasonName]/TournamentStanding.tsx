import { auth } from "@/lib/auth";
import type { ScorePoliciesLeaderboardEntry } from "@observatory/lib/api";
import { getRepo } from "@observatory/lib/repo/server";
import { getSeasonStageContext } from "@observatory/lib/tournament/api";

import { CopySubmitButton } from "./CopySubmitButton";

export async function TournamentStanding({
  seasonName,
}: {
  seasonName: string;
}) {
  const [repo, session] = await Promise.all([getRepo(), auth()]);
  const stageContext = await getSeasonStageContext(repo, seasonName);

  const progress = stageContext.progress;
  if (!progress?.started) return null;

  const scorePoliciesPool = stageContext.scorePoliciesPool;
  const stageFlow = progress.stage_flow;
  const totalStages = stageFlow.length;
  const isComplete = stageFlow.every((s) => s.status === "complete");

  // Fetch score-policies leaderboard if available
  let scorePoliciesEntries: ScorePoliciesLeaderboardEntry[] = [];
  if (scorePoliciesPool) {
    scorePoliciesEntries = (await repo.getSeasonStageLeaderboard(
      seasonName,
      "score-policies",
      scorePoliciesPool,
    )) as ScorePoliciesLeaderboardEntry[];
  }

  const totalPolicyCount = scorePoliciesEntries.length;
  const userId = session?.user?.id ?? null;

  // Fetch user's policies to cross-reference with score-policies leaderboard
  const myPolicies = userId
    ? await repo.getSeasonPolicies(seasonName, { mine: true })
    : [];
  const myPolicyIds = new Set(myPolicies.map((p) => p.policy.id));

  const myScoreEntries = scorePoliciesEntries.filter((e) =>
    myPolicyIds.has(e.policy.id),
  );
  const bestEntry =
    myScoreEntries.length > 0
      ? myScoreEntries.reduce((best, e) =>
          e.placement_score < best.placement_score ? e : best,
        )
      : null;

  if (bestEntry) {
    const policyName = bestEntry.policy.name;
    const policyVersion = bestEntry.policy.version;
    const label = policyName
      ? `${policyName}${policyVersion != null ? `:v${policyVersion}` : ""}`
      : null;

    // Count how many stage pools the user's best policy actually participated in
    const stagePools = new Set(stageFlow.map((s) => s.input_pool));
    const bestPolicy = myPolicies.find(
      (p) => p.policy.id === bestEntry.policy.id,
    );
    const stagesAdvanced = bestPolicy
      ? bestPolicy.pools.filter((p) => stagePools.has(p.pool_name)).length
      : totalStages;

    return (
      <div className="space-y-0.5">
        <p className="text-foreground text-base font-semibold">
          {label && (
            <>
              <span className="font-bold">{label}</span> &mdash;{" "}
            </>
          )}
          finished <span className="text-accent-strong">#{bestEntry.rank}</span>{" "}
          of {totalPolicyCount}.{" "}
          <span className="font-medium">
            Placement score: {bestEntry.placement_score.toFixed(2)}
          </span>
          {bestEntry.team_appearances > 0 && (
            <span className="text-foreground-muted font-normal">
              {" "}
              &middot; {bestEntry.team_appearances} team appearance
              {bestEntry.team_appearances !== 1 ? "s" : ""}
            </span>
          )}
        </p>
        <p className="text-foreground-muted text-sm">
          {totalStages > 1 && (
            <>
              Advanced through {stagesAdvanced} of {totalStages} stages.{" "}
            </>
          )}
          {isComplete ? (
            <>This tournament is complete.</>
          ) : (
            <CopySubmitButton
              seasonName={seasonName}
              policyName={bestEntry.policy.name ?? undefined}
            />
          )}
        </p>
      </div>
    );
  }

  // No user policies or not logged in
  return (
    <div className="space-y-0.5">
      <p className="text-foreground text-base font-semibold">
        {totalPolicyCount > 0
          ? `${totalPolicyCount} ${totalPolicyCount === 1 ? "policy" : "policies"} competed across ${totalStages} stage${totalStages !== 1 ? "s" : ""}.`
          : `Tournament in progress across ${totalStages} stage${totalStages !== 1 ? "s" : ""}.`}
      </p>
      <p className="text-foreground-muted text-sm">
        {isComplete ? (
          <>This tournament is complete.</>
        ) : (
          <>
            Submit a policy to join.{" "}
            <CopySubmitButton seasonName={seasonName} />
          </>
        )}
      </p>
    </div>
  );
}
