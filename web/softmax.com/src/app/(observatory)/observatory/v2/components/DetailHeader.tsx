"use client";

import { ReactNode } from "react";

import { Breadcrumbs, BreadcrumbItem } from "./Breadcrumbs";

type DetailHeaderProps = {
  breadcrumbs?: BreadcrumbItem[];
  title: ReactNode;
  subtitle?: ReactNode;
  media?: ReactNode;
  right?: ReactNode;
};

export function DetailHeader({
  breadcrumbs,
  title,
  subtitle,
  media,
  right,
}: DetailHeaderProps) {
  return (
    <>
      {breadcrumbs && <Breadcrumbs items={breadcrumbs} />}
      <div className="mb-6 flex items-end justify-between gap-4 border-b border-[var(--border)] pb-3">
        <div
          className={media ? "mt-4 flex min-w-0 items-center gap-4" : "min-w-0"}
        >
          {media ? <div className="shrink-0">{media}</div> : null}
          <div className="min-w-0">
            <h1
              className={`mb-0 text-[32px] leading-[1.1] font-[var(--font-serif)] text-[var(--ink)] ${
                media ? "mt-0" : "mt-4"
              }`}
            >
              {title}
            </h1>
            {subtitle !== undefined && (
              <div className="flex max-w-[720px] flex-wrap items-center gap-3 text-[13px] text-[var(--text-muted)] italic">
                {subtitle}
              </div>
            )}
          </div>
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </div>
    </>
  );
}
