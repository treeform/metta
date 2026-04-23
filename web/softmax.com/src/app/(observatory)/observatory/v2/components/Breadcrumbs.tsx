"use client";

import { Fragment } from "react";

import { ICONS } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export type BreadcrumbItem = {
  label: string;
  icon?: string;
  onClick?: () => void;
};

export function GameBreadcrumb({
  trailing,
}: {
  trailing: { label: string; icon?: string };
}) {
  const { data, setActiveTab } = useV2Explorer();
  const singleGame = data.games.length === 1 ? data.games[0] : null;
  if (!singleGame) return null;
  return (
    <Breadcrumbs
      items={[
        {
          label: singleGame.name,
          icon: ICONS.game,
          onClick: () => setActiveTab("leagues"),
        },
        trailing,
      ]}
    />
  );
}

export function Breadcrumbs({ items }: { items: BreadcrumbItem[] }) {
  return (
    <nav className="mb-4 flex items-center gap-1.5 text-[12px]">
      {items.map((item, i) => (
        <Fragment key={i}>
          {i > 0 && (
            <span className="text-[var(--fg-muted)] opacity-40">/</span>
          )}
          {item.onClick ? (
            <button
              type="button"
              onClick={item.onClick}
              className="flex items-center gap-1 text-[var(--fg-muted)] hover:text-[var(--accent-strong)]"
            >
              {item.icon && <span>{item.icon}</span>}
              {item.label}
            </button>
          ) : (
            <span className="flex items-center gap-1 text-[var(--fg)]">
              {item.icon && <span>{item.icon}</span>}
              {item.label}
            </span>
          )}
        </Fragment>
      ))}
    </nav>
  );
}
