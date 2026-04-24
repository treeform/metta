"use client";

import { ReactNode } from "react";

import { Breadcrumbs, BreadcrumbItem } from "./Breadcrumbs";

type DetailHeaderProps = {
  breadcrumbs?: BreadcrumbItem[];
  title: ReactNode;
  subtitle?: ReactNode;
  right?: ReactNode;
};

export function DetailHeader({
  breadcrumbs,
  title,
  subtitle,
  right,
}: DetailHeaderProps) {
  return (
    <>
      {breadcrumbs && <Breadcrumbs items={breadcrumbs} />}
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-[20px] font-bold">{title}</h2>
          {subtitle !== undefined && (
            <div className="mt-1 flex flex-wrap items-center gap-3 text-[13px] text-[var(--fg-muted)]">
              {subtitle}
            </div>
          )}
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </div>
    </>
  );
}
