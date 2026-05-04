"use client";

import { Fragment } from "react";

export type BreadcrumbItem = {
  label: string;
  onClick?: () => void;
};

export function Breadcrumbs({ items }: { items: BreadcrumbItem[] }) {
  return (
    <nav className="mb-4 flex items-center gap-1.5 text-[12px] italic">
      {items.map((item, i) => (
        <Fragment key={i}>
          {i > 0 && (
            <span className="text-[var(--fg-muted)] opacity-40">/</span>
          )}
          {item.onClick ? (
            <button
              type="button"
              onClick={item.onClick}
              className="text-[var(--fg-muted)] hover:text-[var(--accent-strong)]"
            >
              {item.label}
            </button>
          ) : (
            <span className="text-[var(--fg)]">{item.label}</span>
          )}
        </Fragment>
      ))}
    </nav>
  );
}
