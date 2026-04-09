import type { RecentMatchSummary } from "@observatory/lib/api";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { Card } from "./Card";
import { MatchStatusBadge } from "./MatchStatusBadge";

export function RecentMatchesCard({
  matches,
}: {
  matches: RecentMatchSummary[];
}) {
  if (matches.length === 0) {
    return (
      <Card title="Recent Matches">
        <p className="text-foreground-muted text-sm">No matches yet.</p>
      </Card>
    );
  }

  return (
    <Card title="Recent Matches">
      <div className="space-y-3">
        {matches.map((m) => (
          <div
            key={m.match_id}
            className="border-border flex items-center justify-between gap-3 border-b pb-3 last:border-0 last:pb-0"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <MatchStatusBadge status={m.status} />
                <span className="text-foreground truncate text-sm font-medium">
                  {m.policy_name} v{m.policy_version}
                </span>
              </div>
              <div className="text-foreground-muted mt-0.5 text-xs">
                {m.season_name} · {m.opponent_count} opponent
                {m.opponent_count !== 1 ? "s" : ""}
              </div>
            </div>
            <div className="shrink-0 text-right">
              {m.score != null ? (
                <span className="text-foreground text-sm font-medium">
                  {m.score.toFixed(1)}
                </span>
              ) : (
                <span className="text-foreground-muted text-sm">
                  {"\u2014"}
                </span>
              )}
              <div className="text-foreground-muted text-xs">
                {formatRelativeTime(m.created_at)}
              </div>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
