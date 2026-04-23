"use client";

import Link from "next/link";
import { useMemo } from "react";

import { StyledLink } from "@observatory/components/StyledLink";
import { Tooltip } from "@observatory/components/Tooltip";
import type { PolicyRow, SeasonSummary } from "@observatory/lib/api";
import { matchesRoute } from "@observatory/lib/routes";
import { buildPolicyDetailHref } from "@observatory/utils/buildPolicyDetailHref";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";
import { formatPolicyVersion } from "@observatory/utils/format";
import { formatVoR } from "@observatory/utils/formatVoR";
import { formatVoRShort } from "@observatory/utils/formatVoR";

const MAX_VISIBLE = 50;

type ActiveRanking = {
  rank: number | null;
  score: number | null;
  totalRanked: number;
  seasonDisplayName: string;
};

type FreeplayInfo = {
  seasonName: string;
  seasonDisplayName: string;
  mode: "freeplay" | "tournament";
  matches: number;
  matchesRemaining: number;
  pool: string;
  retired: boolean;
};

function poolLabel(pool: string, retired: boolean): string {
  if (retired) return "Retired";
  switch (pool) {
    case "qualifying":
      return "Qualifying";
    case "playing":
      return "Playing";
    default:
      return pool.charAt(0).toUpperCase() + pool.slice(1);
  }
}

export function RecentUploads({
  policies,
  memberships,
  seasons,
  activeSeasonNames = [],
  activeRankings = {},
  freeplayByVersion = {},
}: {
  policies: PolicyRow[];
  memberships: Record<string, string[]>;
  seasons: SeasonSummary[];
  activeSeasonNames?: string[];
  activeRankings?: Record<string, ActiveRanking[]>;
  freeplayByVersion?: Record<string, FreeplayInfo[]>;
}) {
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

  const visible = sorted.slice(0, MAX_VISIBLE);

  return (
    <div>
      <div className="text-foreground-muted mb-1.5 font-serif text-[10px] font-semibold tracking-widest uppercase">
        Recent uploads
      </div>
      <div className="ink-scroll-y max-h-44 overflow-y-auto">
        {visible.map((p, i) => {
          const versionId = p.latest_version_id ?? "";
          const policySeasons = memberships[versionId] ?? [];
          const seasonList = policySeasons.map(
            (name) => seasonNames.get(name) ?? name,
          );
          const active = policySeasons.some((s) => activeSet.has(s));
          const rankings = activeRankings[versionId] ?? [];
          const freeplay = freeplayByVersion[versionId] ?? [];

          const policyLabel = formatPolicyVersion(
            p.latest_version != null
              ? { name: p.name, version: p.latest_version }
              : null,
            p.latest_version_id ?? p.id,
          );

          return (
            <span
              key={p.id}
              className={`flex w-full items-baseline gap-x-2 py-1 text-[11px] leading-snug ${
                i < visible.length - 1 ? "border-border-subtle border-b" : ""
              }`}
            >
              {/* Active indicator */}
              {active && (
                <span
                  className="ink-pulse bg-ink-sage relative top-[-1px] inline-block h-1.5 w-1.5 shrink-0 rounded-full"
                  aria-label="Active in tournament"
                  title="Active in tournament"
                />
              )}

              {/* Policy name — tooltip on hover */}
              <Tooltip
                placement="bottom-start"
                offsetPx={4}
                className="min-w-[220px] px-3 py-2.5"
                render={() => (
                  <div className="space-y-2">
                    {/* Header */}
                    <div>
                      <div className="text-foreground font-serif text-sm font-semibold">
                        {policyLabel}
                      </div>
                      {p.version_count > 1 && (
                        <div className="text-foreground-muted/60 text-[10px]">
                          {p.version_count} versions
                        </div>
                      )}
                    </div>

                    {/* Active season placements */}
                    {rankings.length > 0 && (
                      <div className="border-border-subtle space-y-1 border-t pt-2">
                        {rankings.map((r) => (
                          <div
                            key={r.seasonDisplayName}
                            className="flex items-baseline justify-between gap-3"
                          >
                            <span className="text-foreground-muted font-serif text-[11px] italic">
                              {r.seasonDisplayName}
                            </span>
                            <span className="shrink-0 text-[11px]">
                              {r.rank != null && (
                                <span className="text-ink-navy font-semibold">
                                  #{r.rank}
                                  <span className="text-foreground-muted/50 font-normal">
                                    {" "}
                                    of {r.totalRanked}
                                  </span>
                                </span>
                              )}
                              {r.score != null && (
                                <span className="text-foreground ml-1.5 font-medium">
                                  {formatVoR(r.score)}
                                </span>
                              )}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Freeplay status */}
                    {freeplay.length > 0 && (
                      <div className="border-border-subtle space-y-1.5 border-t pt-2">
                        {freeplay.map((f) => (
                          <div key={f.seasonName} className="space-y-0.5">
                            <div className="text-foreground-muted font-serif text-[11px] italic">
                              {f.seasonDisplayName}
                            </div>
                            <div className="text-foreground-muted/70 flex items-baseline gap-2 text-[10px]">
                              <span>
                                {f.matches} match
                                {f.matches !== 1 ? "es" : ""}
                              </span>
                              {f.matchesRemaining > 0 && (
                                <span>{f.matchesRemaining} remaining</span>
                              )}
                              <span
                                className={
                                  f.retired
                                    ? "text-ink-terracotta"
                                    : "text-foreground-muted/50"
                                }
                              >
                                {poolLabel(f.pool, f.retired)}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Season memberships (when no rankings and no freeplay) */}
                    {rankings.length === 0 &&
                      freeplay.length === 0 &&
                      seasonList.length > 0 && (
                        <div className="border-border-subtle border-t pt-2">
                          <div className="text-foreground-muted/60 text-[10px] font-semibold tracking-wider uppercase">
                            Entered in
                          </div>
                          {seasonList.map((name) => (
                            <div
                              key={name}
                              className="text-foreground-muted font-serif text-[11px] italic"
                            >
                              {name}
                            </div>
                          ))}
                        </div>
                      )}

                    {/* Timestamps */}
                    <div className="border-border-subtle text-foreground-muted/50 border-t pt-2 text-[10px]">
                      <div>
                        Uploaded{" "}
                        {formatDate(
                          p.latest_version_created_at ?? p.created_at,
                        )}
                      </div>
                      {p.created_at !== p.latest_version_created_at && (
                        <div>Created {formatDate(p.created_at)}</div>
                      )}
                    </div>
                  </div>
                )}
              >
                <StyledLink
                  href={buildPolicyDetailHref(p.name, {
                    version: p.latest_version,
                  })}
                  className="text-foreground shrink-0 font-serif text-xs font-semibold decoration-dotted underline-offset-2 hover:underline"
                >
                  {policyLabel}
                </StyledLink>
              </Tooltip>

              {/* Rank + VoR or season name */}
              {rankings.length > 0
                ? rankings.map((r) =>
                    r.rank != null || r.score != null ? (
                      <span
                        key={r.seasonDisplayName}
                        className="text-foreground-muted shrink-0 font-serif text-[10px]"
                      >
                        {r.rank != null && (
                          <>
                            <span className="text-ink-navy font-semibold">
                              #{r.rank}
                            </span>
                            <span className="text-foreground-muted/50">
                              /{r.totalRanked}
                            </span>
                          </>
                        )}
                        {r.score != null && (
                          <span className="text-foreground-muted/70 ml-0.5">
                            {formatVoRShort(r.score)}
                          </span>
                        )}
                      </span>
                    ) : null,
                  )
                : seasonList.length > 0
                  ? seasonList.map((name) => (
                      <span
                        key={name}
                        className="text-foreground-muted/50 min-w-0 truncate font-serif text-[10px] italic"
                      >
                        {name}
                      </span>
                    ))
                  : null}

              {/* Match links */}
              {freeplay.map((f) => (
                <Link
                  key={f.seasonName}
                  href={matchesRoute(f.seasonName, {
                    policy_version_ids: [versionId],
                    mode: f.mode,
                  })}
                  aria-label={`View matches in ${f.seasonDisplayName}`}
                  className="text-foreground-muted/40 hover:text-ink-navy shrink-0 font-serif text-[10px] italic transition-colors"
                >
                  {freeplay.length > 1
                    ? `${f.seasonDisplayName} matches`
                    : "matches"}
                </Link>
              ))}

              {/* Timestamp — right-aligned */}
              <span className="text-foreground-muted/35 ml-auto shrink-0 font-serif text-[10px] italic">
                {formatRelativeTime(
                  p.latest_version_created_at ?? p.created_at,
                )}
              </span>
            </span>
          );
        })}
      </div>
    </div>
  );
}
