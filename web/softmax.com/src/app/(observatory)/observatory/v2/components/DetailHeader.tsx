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
      <div className="mb-6 flex items-end justify-between gap-4 border-b border-[var(--border)] pb-3">
        <div className="min-w-0">
          <h1 className="mt-1 text-[32px] leading-none font-[var(--font-serif)] text-[var(--ink)]">
            {title}
          </h1>
          {subtitle !== undefined && (
            <div className="mt-1.5 flex max-w-[720px] flex-wrap items-center gap-3 text-[13px] text-[var(--text-muted)] italic">
              {subtitle}
            </div>
          )}
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </div>
    </>
  );
}
