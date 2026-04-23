import Link from "next/link";

import { auth } from "@/lib/auth";
import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import { getRepo } from "@observatory/lib/repo/server";
import { policyVersionRoute } from "@observatory/lib/routes";
import { formatVoR } from "@observatory/utils/formatVoR";

export async function FreeplayStanding({ seasonName }: { seasonName: string }) {
  const [repo, session] = await Promise.all([getRepo(), auth()]);
  const userId = session?.user?.id ?? null;
  if (!userId) return null;

  const results = await repo.getFreeplayResults(seasonName);
  if (results.length === 0) return null;

  const myPolicies = results.filter((r) => r.freeplay.user_id === userId);
  if (myPolicies.length === 0) {
    return (
      <div className="space-y-0.5">
        <p className="text-foreground text-base font-semibold">
          {results.length} {results.length === 1 ? "player" : "players"}{" "}
          competing
        </p>
        <p className="text-foreground-muted text-sm">
          Submit a policy to join.
        </p>
        <CopyCodeBlock
          code={`cogames upload --policy "class=your.PolicyClass" --name "$USER.my-policy" --season "${seasonName}"`}
        />
      </div>
    );
  }

  // Find best policy by score
  const sorted = [...results].sort(
    (a, b) => b.leaderboard.score - a.leaderboard.score,
  );
  const rankByPolicyId = new Map(
    sorted.map((r, i) => [r.leaderboard.policy.id, i + 1]),
  );

  const bestMyPolicy = myPolicies.reduce((best, p) =>
    p.leaderboard.score > best.leaderboard.score ? p : best,
  );
  const myRank = rankByPolicyId.get(bestMyPolicy.leaderboard.policy.id);

  // Gap to next rank
  let gapToNext: { rank: number; gap: number } | null = null;
  if (myRank && myRank > 1) {
    const abovePolicy = sorted[myRank - 2];
    if (abovePolicy) {
      gapToNext = {
        rank: myRank - 1,
        gap: abovePolicy.leaderboard.score - bestMyPolicy.leaderboard.score,
      };
    }
  }

  return (
    <div className="space-y-0.5">
      <p className="text-foreground text-base font-semibold">
        {bestMyPolicy.leaderboard.policy.name && (
          <>
            <Link
              href={policyVersionRoute(bestMyPolicy.leaderboard.policy.id)}
              className="ink-link font-bold"
            >
              {bestMyPolicy.leaderboard.policy.name}
              {bestMyPolicy.leaderboard.policy.version != null &&
                `:v${bestMyPolicy.leaderboard.policy.version}`}
            </Link>{" "}
            &mdash;{" "}
          </>
        )}
        ranked #{myRank ?? "?"} of {results.length}.{" "}
        <span className="font-medium">
          VoR {formatVoR(bestMyPolicy.leaderboard.score)}
        </span>
        {bestMyPolicy.leaderboard.matches > 0 && (
          <span className="text-foreground-muted font-normal">
            {" "}
            &middot; {bestMyPolicy.leaderboard.matches} matches played
          </span>
        )}
      </p>
      {gapToNext && (
        <p className="text-foreground-muted text-sm">
          {formatVoR(gapToNext.gap)} VoR to reach #{gapToNext.rank}.
        </p>
      )}
      <CopyCodeBlock
        code={`cogames upload --policy "class=your.PolicyClass" --name "${bestMyPolicy.leaderboard.policy.name ?? "$USER.my-policy"}" --season "${seasonName}"`}
      />
    </div>
  );
}
