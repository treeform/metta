"use client";

import { TD } from "@observatory/components/Table";

import { GameBreadcrumb } from "../components/Breadcrumbs";
import { ListPanel } from "../components/ListPanel";
import { formatDate, ICONS, IconLabel } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function ModsList() {
  const { data, setDetailView } = useV2Explorer();
  return (
    <div className="space-y-4">
      <GameBreadcrumb trailing={{ label: "Mods", icon: ICONS.mod }} />
      <ListPanel
        title="Mods"
        headers={["Mod", "Game", "Owner", "Created"]}
        items={data.mods}
        getKey={(mod) => mod.id}
        onRowClick={(mod) => setDetailView({ type: "mod", id: mod.id })}
        emptyMessage="No mods yet."
        renderCells={(mod) => (
          <>
            <TD>
              <div className="font-medium text-[var(--accent-strong)]">
                <IconLabel icon={ICONS.mod}>{mod.name}</IconLabel>
              </div>
              <div className="text-xs text-[var(--text-muted)]">{mod.slug}</div>
            </TD>
            <TD>{mod.game.name}</TD>
            <TD>{mod.owner_user_id}</TD>
            <TD>{formatDate(mod.created_at)}</TD>
          </>
        )}
      />
    </div>
  );
}
