"use client";

import { useMemo, useState } from "react";

import { StyledLink } from "@observatory/components/StyledLink";
import type { PolicyRow, SeasonSummary } from "@observatory/lib/api";
import { buildPolicyDetailHref } from "@observatory/utils/buildPolicyDetailHref";
import { formatRelativeTime } from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";

const COLLAPSED_COUNT = 8;

export function RecentUploads({
  policies,
  memberships,
  seasons,
  activeSeasonNames = [],
}: {
  policies: PolicyRow[];
  memberships: Record<string, string[]>;
  seasons: SeasonSummary[];
  activeSeasonNames?: string[];
}) {
  const [expanded, setExpanded] = useState(false);
  const seasonNames = useMemo(
    () => new Map(seasons.map((s) => [s.name, s.display_name])),
    [seasons],
  );

  const activeSet = useMemo(
    () => new Set(activeSeasonNames),
    [activeSeasonNames],
  );

  // Sort active policies to top, preserving recency within each group
  const sorted = useMemo(() => {
    const isActive = (p: PolicyRow) =>
      (memberships[p.latest_version_id ?? ""] ?? []).some((s) =>
        activeSet.has(s),
      );
    return [...policies].sort((a, b) => {
      const aActive = isActive(a) ? 0 : 1;
      const bActive = isActive(b) ? 0 : 1;
      return aActive - bActive;
    });
  }, [policies, memberships, activeSet]);

  const visible = expanded ? sorted : sorted.slice(0, COLLAPSED_COUNT);
  const hasMore = sorted.length > COLLAPSED_COUNT;

  return (
    <div>
      <p className="text-foreground-muted mb-1 font-serif text-xs italic">
        Recent uploads
      </p>
      <div>
        {visible.map((p) => {
          const policySeasons = memberships[p.latest_version_id ?? ""] ?? [];
          const seasonList = policySeasons.map(
            (name) => seasonNames.get(name) ?? name,
          );
          const active = policySeasons.some((s) => activeSet.has(s));

          return (
            <div
              key={p.id}
              className="border-border flex flex-wrap items-center gap-x-2 gap-y-0.5 border-b py-1 text-xs last:border-b-0"
            >
              {active && (
                <span
                  className="ink-pulse bg-ink-sage inline-block h-1.5 w-1.5 shrink-0 rounded-full"
                  title="Active in tournament"
                />
              )}
              <StyledLink
                href={buildPolicyDetailHref(p.name, {
                  version: p.latest_version,
                })}
                className="text-foreground font-medium"
              >
                {formatPolicyVersion(
                  p.latest_version != null
                    ? { name: p.name, version: p.latest_version }
                    : null,
                  p.latest_version_id ?? p.id,
                )}
              </StyledLink>
              <span className="text-foreground-muted">
                {formatRelativeTime(
                  p.latest_version_created_at ?? p.created_at,
                )}
              </span>
              {seasonList.length > 0 ? (
                seasonList.map((name) => (
                  <span
                    key={name}
                    className="text-foreground-muted/70 font-serif text-[10px] italic"
                  >
                    {name}
                  </span>
                ))
              ) : (
                <span className="text-foreground-muted/50 font-serif text-[10px] italic">
                  not submitted
                </span>
              )}
            </div>
          );
        })}
      </div>
      {hasMore && (
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="text-foreground-muted hover:text-foreground mt-1 cursor-pointer font-serif text-xs italic"
        >
          {expanded
            ? "show less"
            : `+${policies.length - COLLAPSED_COUNT} more uploads`}
        </button>
      )}
    </div>
  );
}
