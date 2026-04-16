"use client";

import { ReactNode } from "react";

import { Breadcrumbs, BreadcrumbItem } from "./Breadcrumbs";

type DetailHeaderProps = {
  breadcrumbs?: BreadcrumbItem[];
  title: ReactNode;
  subtitle?: ReactNode;
};

export function DetailHeader({
  breadcrumbs,
  title,
  subtitle,
}: DetailHeaderProps) {
  return (
    <>
      {breadcrumbs && <Breadcrumbs items={breadcrumbs} />}
      <div className="mb-4">
        <h2 className="text-[20px] font-bold">{title}</h2>
        {subtitle !== undefined && (
          <div className="mt-1 flex flex-wrap items-center gap-3 text-[13px] text-[var(--fg-muted)]">
            {subtitle}
          </div>
        )}
      </div>
    </>
  );
}
