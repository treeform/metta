import type { RecentMatchSummary } from "@observatory/lib/api";
import { formatRelativeTime } from "@observatory/utils/datetime";
import { formatVoRShort as formatVoR } from "@observatory/utils/formatVoR";

export function RecentMatchesCard({
  matches,
}: {
  matches: RecentMatchSummary[];
}) {
  if (matches.length === 0) {
    return null;
  }

  const completed = matches.filter(
    (m) => m.status === "completed" && m.score != null,
  );
  const avgVoR =
    completed.length > 0
      ? completed.reduce((sum, m) => sum + (m.score ?? 0), 0) / completed.length
      : null;
  const bestVoR =
    completed.length > 0 ? Math.max(...completed.map((m) => m.score!)) : null;

  const topMatches = [...completed]
    .sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
    .slice(0, 5);

  return (
    <div>
      <h2 className="text-foreground mb-1 text-lg font-semibold">
        Recent Matches
      </h2>
      <p className="text-foreground-muted mb-3 text-sm">
        {completed.length} played
        {avgVoR != null ? ` \u00b7 avg VoR ${formatVoR(avgVoR)}` : ""}
        {bestVoR != null ? ` \u00b7 best ${formatVoR(bestVoR)}` : ""}
      </p>
      <div className="space-y-2">
        {topMatches.map((m) => (
          <div
            key={m.match_id}
            className="border-border flex items-center justify-between gap-3 border-b pb-2 last:border-0 last:pb-0"
          >
            <div className="min-w-0">
              <span className="text-foreground text-sm font-medium">
                {m.policy_name} v{m.policy_version}
              </span>
              <div className="text-foreground-muted text-xs">
                {m.season_name} &middot; {m.opponent_count} opponent
                {m.opponent_count !== 1 ? "s" : ""}
              </div>
            </div>
            <div className="shrink-0 text-right">
              <span className="text-foreground text-sm font-medium">
                {m.score != null ? formatVoR(m.score) : "\u2014"}
              </span>
              <div className="text-foreground-muted text-xs">
                {formatRelativeTime(m.created_at)}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
