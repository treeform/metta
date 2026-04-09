import type { MyDashboardResponse } from "@observatory/lib/api";

export function QuickStatsBar({
  stats,
}: {
  stats: MyDashboardResponse["stats"];
}) {
  const items = [
    { label: "Lineages", value: stats.total_policies },
    { label: "Policies", value: stats.total_versions },
    { label: "Matches", value: stats.total_matches_played },
    {
      label: "Best Rank",
      value: stats.best_rank ? `#${stats.best_rank}` : "\u2014",
      sub: stats.best_rank_season ?? undefined,
    },
    { label: "Tournaments", value: stats.seasons_entered },
  ];

  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
      {items.map((item) => (
        <div
          key={item.label}
          className="bg-surface border-border rounded-lg border p-4 shadow-sm"
        >
          <p className="text-foreground-muted text-xs font-medium tracking-wide uppercase">
            {item.label}
          </p>
          <p className="text-foreground mt-1 text-2xl font-semibold">
            {item.value}
          </p>
          {item.sub && (
            <p className="text-foreground-muted mt-0.5 text-xs">{item.sub}</p>
          )}
        </div>
      ))}
    </div>
  );
}
