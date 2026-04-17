import type {
  PolicyVersionRow,
  PolicyVersionScore,
  PolicyRanking,
} from "@observatory/lib/api";
import { formatRelativeTime } from "@observatory/utils/datetime";
import { seasonRoute, policyVersionRoute } from "@observatory/lib/routes";
import { StyledLink } from "@observatory/components/StyledLink";

type Props = {
  versions: PolicyVersionRow[]; // sorted newest-first (v3, v2, v1) — need to reverse for display
  versionScores: PolicyVersionScore[];
  versionMemberships: Record<string, string[]>; // versionId → season names
  latestVersionRankings?: PolicyRanking[];
  totalRanked?: number;
};

function formatScore(score: number): string {
  return score >= 0 ? `+${score.toFixed(1)}` : score.toFixed(1);
}

function getBestScore(
  versionId: string,
  versionScores: PolicyVersionScore[],
): { score: number; matchCount: number; seasonName: string } | null {
  const scores = versionScores.filter((s) => s.policy_version_id === versionId);
  if (scores.length === 0) return null;

  // Find highest score across all seasons
  const best = scores.reduce((prev, curr) =>
    curr.score > prev.score ? curr : prev,
  );

  return {
    score: best.score,
    matchCount: best.match_count,
    seasonName: best.season_name,
  };
}

export function LineageTimeline({
  versions,
  versionScores,
  versionMemberships,
  latestVersionRankings = [],
  totalRanked = 0,
}: Props) {
  // Reverse to show oldest first (v1, v2, v3)
  const displayVersions = [...versions].reverse();

  return (
    <div className="ink-scroll-y max-h-[420px] overflow-y-auto pr-1">
      <div className="relative">
        {displayVersions.map((version, idx) => {
          const isLatest = idx === displayVersions.length - 1;
          const bestScore = getBestScore(version.id, versionScores);
          const seasons = versionMemberships[version.id] || [];

          // Calculate delta from previous version
          let delta: { value: number; improved: boolean } | null = null;
          if (idx > 0 && bestScore) {
            const prevVersion = displayVersions[idx - 1];
            const prevBestScore = getBestScore(prevVersion.id, versionScores);
            if (prevBestScore) {
              const diff = bestScore.score - prevBestScore.score;
              delta = {
                value: diff,
                improved: diff > 0,
              };
            }
          }

          return (
            <div key={version.id} className="relative flex items-start py-4">
              {/* Vertical line */}
              {!isLatest && (
                <div className="border-border absolute top-[28px] left-[5px] h-full w-px border-l-2" />
              )}

              {/* Circle node */}
              <div className="relative z-10 mt-1 mr-3 flex-shrink-0">
                {isLatest ? (
                  <div className="bg-foreground h-3 w-3 rounded-full" />
                ) : (
                  <div className="border-foreground bg-background h-3 w-3 rounded-full border-2" />
                )}
              </div>

              {/* Content */}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs">
                  <StyledLink
                    href={policyVersionRoute(version.id)}
                    className="text-sm font-semibold"
                  >
                    v{version.version}
                  </StyledLink>

                  <span className="text-foreground-muted">
                    {formatRelativeTime(version.created_at)}
                  </span>

                  {seasons.length > 0 && (
                    <>
                      <span className="text-foreground-muted">·</span>
                      <div className="flex flex-wrap gap-x-1">
                        {seasons.map((seasonName, i) => (
                          <span key={seasonName}>
                            <StyledLink href={seasonRoute(seasonName)}>
                              {seasonName}
                            </StyledLink>
                            {i < seasons.length - 1 && (
                              <span className="text-foreground-muted">, </span>
                            )}
                          </span>
                        ))}
                      </div>
                    </>
                  )}

                  {bestScore && (
                    <>
                      <span className="text-foreground-muted">·</span>
                      <span>
                        VoR {formatScore(bestScore.score)}
                        {delta && (
                          <span
                            className={
                              delta.improved
                                ? "text-ink-sage ml-1"
                                : "text-ink-terracotta ml-1"
                            }
                          >
                            ({formatScore(delta.value)}{" "}
                            {delta.improved ? "↑" : "↓"})
                          </span>
                        )}
                      </span>
                      <span className="text-foreground-muted">·</span>
                      <span className="text-foreground-muted">
                        {bestScore.matchCount}{" "}
                        {bestScore.matchCount === 1 ? "match" : "matches"}
                      </span>
                    </>
                  )}

                  {!bestScore && (
                    <>
                      <span className="text-foreground-muted">·</span>
                      <span className="text-foreground-muted">No matches</span>
                    </>
                  )}
                </div>

                {isLatest && (
                  <div className="text-foreground-muted mt-1 flex flex-wrap items-center gap-x-2 text-xs">
                    <span>Latest version</span>
                    {latestVersionRankings.length > 0 && (
                      <>
                        <span>·</span>
                        {latestVersionRankings.map((r) => {
                          const pct =
                            totalRanked > 1
                              ? Math.ceil((r.rank / totalRanked) * 100)
                              : null;
                          return (
                            <span key={`${r.season_name}-${r.pool_name}`}>
                              <StyledLink href={seasonRoute(r.season_name)}>
                                #{r.rank}
                                {totalRanked > 0 && <span>/{totalRanked}</span>}
                              </StyledLink>
                              {pct != null && (
                                <span className="ml-1">top {pct}%</span>
                              )}
                            </span>
                          );
                        })}
                      </>
                    )}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
