"use client";

import { TD } from "@observatory/components/Table";

import { ListPanel } from "../components/ListPanel";
import { formatDate, ICONS, IconLabel } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function GamesList() {
  const { data, setDetailView } = useV2Explorer();
  return (
    <ListPanel
      title="Games"
      headers={["Name", "Slug", "Owner", "Created"]}
      items={data.games}
      getKey={(game) => game.id}
      onRowClick={(game) => setDetailView({ type: "game", id: game.id })}
      emptyMessage="No games yet."
      renderCells={(game) => (
        <>
          <TD>
            <div className="font-medium text-[var(--accent-strong)]">
              <IconLabel icon={ICONS.game}>{game.name}</IconLabel>
            </div>
            <div className="text-xs text-[var(--text-muted)]">{game.id}</div>
          </TD>
          <TD>{game.slug}</TD>
          <TD>{game.owner_user_id}</TD>
          <TD>{formatDate(game.created_at)}</TD>
        </>
      )}
    />
  );
}
