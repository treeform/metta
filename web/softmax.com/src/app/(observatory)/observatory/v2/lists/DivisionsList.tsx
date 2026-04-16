"use client";

import { TD } from "@observatory/components/Table";

import { GameBreadcrumb } from "../components/Breadcrumbs";
import { ListPanel } from "../components/ListPanel";
import { formatDate, ICONS } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function DivisionsList() {
  const { data, setDetailView } = useV2Explorer();
  return (
    <div className="space-y-4">
      <GameBreadcrumb trailing={{ label: "Divisions", icon: ICONS.division }} />
      <ListPanel
        title="Divisions"
        headers={["Division", "League", "Level", "Created"]}
        items={data.divisions}
        getKey={(division) => division.id}
        onRowClick={(division) =>
          setDetailView({ type: "division", id: division.id })
        }
        emptyMessage="No divisions yet."
        renderCells={(division) => (
          <>
            <TD>
              <div className="font-medium text-[var(--accent-strong)]">
                {division.name}
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                {division.id}
              </div>
            </TD>
            <TD>{division.league.name}</TD>
            <TD>{division.level}</TD>
            <TD>{formatDate(division.created_at)}</TD>
          </>
        )}
      />
    </div>
  );
}
