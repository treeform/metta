import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import { StyledLink } from "@observatory/components/StyledLink";
import type { MyPolicySeason, MyPolicySummary } from "@observatory/lib/api";
import { policyOverviewRoute } from "@observatory/lib/routes";
import { formatVoRShort as formatVoR } from "@observatory/utils/formatVoR";

type RankedPolicy = {
  policy: MyPolicySummary;
  season: MyPolicySeason;
};

function findBestRanked(policies: MyPolicySummary[]): RankedPolicy | null {
  let best: RankedPolicy | null = null;
  for (const p of policies) {
    for (const s of p.seasons) {
      if (
        s.rank != null &&
        (best == null || best.season.rank == null || s.rank < best.season.rank)
      ) {
        best = { policy: p, season: s };
      }
    }
  }
  return best;
}

function findLatest(policies: MyPolicySummary[]): RankedPolicy | null {
  if (policies.length === 0) return null;
  const latest = policies.reduce((a, b) =>
    new Date(a.created_at) > new Date(b.created_at) ? a : b,
  );
  const bestSeason = latest.seasons.reduce<MyPolicySeason | null>((best, s) => {
    if (s.rank == null) return best;
    if (best == null || best.rank == null || s.rank < best.rank) return s;
    return best;
  }, null);
  return bestSeason ? { policy: latest, season: bestSeason } : null;
}

function PolicyLine({ label, rp }: { label: string; rp: RankedPolicy }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
      <span className="text-foreground-muted text-xs font-medium tracking-wide uppercase">
        {label}
      </span>
      <StyledLink
        href={policyOverviewRoute(rp.policy.policy_id)}
        className="text-foreground text-sm font-semibold"
      >
        {rp.policy.policy_name}:v{rp.policy.latest_version}
      </StyledLink>
      <span className="text-foreground-muted text-sm">
        {rp.season.rank != null && (
          <>
            #{rp.season.rank}
            <span className="text-foreground-muted/60">
              /{rp.season.total_ranked}
            </span>
          </>
        )}
        {rp.season.score != null && (
          <>
            {rp.season.rank != null ? " · " : ""}
            VoR{" "}
            <span className="text-foreground font-medium">
              {formatVoR(rp.season.score)}
            </span>
          </>
        )}
        {rp.season.match_count > 0 && (
          <>
            {" "}
            · {rp.season.match_count} match
            {rp.season.match_count === 1 ? "" : "es"}
          </>
        )}
        {rp.season.retired && (
          <span className="text-ink-terracotta"> (retired)</span>
        )}
      </span>
    </div>
  );
}

export function PolicyComparison({
  policies,
}: {
  policies: MyPolicySummary[];
}) {
  const best = findBestRanked(policies);
  const latest = findLatest(policies);

  // No policies at all — prompt to get started
  if (!best && !latest) {
    return (
      <div className="border-border space-y-2 border-t pt-3">
        <p className="text-foreground-muted text-sm">
          No policies yet. Get started in Claude Code:
        </p>
        <CopyCodeBlock code='cogames upload --policy "class=your.PolicyClass" --name "$USER.my-policy"' />
      </div>
    );
  }

  const isSame =
    best && latest && best.policy.policy_id === latest.policy.policy_id;

  // Compute delta if both exist and differ
  const rankDelta =
    best &&
    latest &&
    !isSame &&
    best.season.rank != null &&
    latest.season.rank != null
      ? latest.season.rank - best.season.rank
      : null;
  const vorDelta =
    best &&
    latest &&
    !isSame &&
    best.season.score != null &&
    latest.season.score != null
      ? latest.season.score - best.season.score
      : null;

  return (
    <div className="border-border space-y-2 border-t pt-3">
      {isSame || !latest ? (
        <>
          <PolicyLine label="Top policy" rp={best!} />
        </>
      ) : (
        <>
          {best && <PolicyLine label="Best" rp={best} />}
          <PolicyLine label="Latest" rp={latest} />
          {(rankDelta != null || vorDelta != null) && (
            <p className="text-foreground-muted text-xs">
              {rankDelta != null && rankDelta < 0 && (
                <span className="text-ink-sage">
                  Latest is {Math.abs(rankDelta)} positions higher.{" "}
                </span>
              )}
              {rankDelta != null && rankDelta > 0 && (
                <span className="text-ink-terracotta">
                  Latest is {rankDelta} positions lower.{" "}
                </span>
              )}
              {vorDelta != null && (
                <span>
                  VoR delta: {vorDelta >= 0 ? "+" : ""}
                  {vorDelta.toFixed(2)}
                </span>
              )}
            </p>
          )}
        </>
      )}
      <CopyCodeBlock
        label="Iterate on your policy in Claude Code"
        code='cogames upload --policy "class=your.PolicyClass" --name "$USER.my-policy"'
      />
    </div>
  );
}
