"use client";

import { TD } from "@observatory/components/Table";

import { GameBreadcrumb } from "../components/Breadcrumbs";
import { ListPanel } from "../components/ListPanel";
import { formatDate, ICONS } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function LeaguesList() {
  const { data, setDetailView } = useV2Explorer();
  return (
    <div className="space-y-4">
      <GameBreadcrumb trailing={{ label: "Leagues", icon: ICONS.league }} />
      <ListPanel
        title="Leagues"
        headers={["League", "Game / Mod", "Commissioner", "Created"]}
        items={data.leagues}
        getKey={(league) => league.id}
        onRowClick={(league) =>
          setDetailView({ type: "league", id: league.id })
        }
        emptyMessage="No leagues yet."
        renderCells={(league) => (
          <>
            <TD>
              <span className="font-medium text-[var(--accent-strong)]">
                {league.name}
              </span>
              <div className="text-xs text-[var(--text-muted)]">
                {league.id} · {league.slug}
              </div>
            </TD>
            <TD>
              <div>{league.game.name}</div>
              <div className="text-xs text-[var(--text-muted)]">
                {league.mod.name}
              </div>
            </TD>
            <TD>
              <div>{league.commissioner_key}</div>
              <div className="text-xs text-[var(--text-muted)]">
                {league.rules ? JSON.stringify(league.rules) : "No rules JSON"}
              </div>
            </TD>
            <TD>{formatDate(league.created_at)}</TD>
          </>
        )}
      />
    </div>
  );
}
