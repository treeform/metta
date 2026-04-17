"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import type {
  RecentMatchSummary,
  SeasonMatchSummary,
} from "@observatory/lib/api";
import {
  episodeReportRoute,
  episodeRoute,
  policyRoute,
} from "@observatory/lib/routes";
import { formatVoRShort as formatVoR } from "@observatory/utils/formatVoR";

function formatTimeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

const VISIBLE_COUNT = 10;

export function Last24HoursCard({
  matches,
  allMatches = [],
}: {
  matches: RecentMatchSummary[];
  allMatches?: SeasonMatchSummary[];
}) {
  // Lookup map for enriched match data (opponent names, pool, episode)
  const matchLookup = useMemo(() => {
    const map = new Map<string, SeasonMatchSummary>();
    for (const m of allMatches) map.set(m.id, m);
    return map;
  }, [allMatches]);

  // Per-policy running average: compute each policy's average score across ALL
  // their completed matches (not just last 24h). A match that scores above the
  // policy's overall average pulled their ranking up; below pulled it down.
  const policyAvgScores = useMemo(() => {
    const totals = new Map<string, { sum: number; count: number }>();
    for (const m of matches) {
      if (m.status !== "completed" || m.score == null) continue;
      const t = totals.get(m.policy_name) ?? { sum: 0, count: 0 };
      t.sum += m.score;
      t.count++;
      totals.set(m.policy_name, t);
    }
    const avgs = new Map<string, number>();
    for (const [name, { sum, count }] of totals) {
      avgs.set(name, sum / count);
    }
    return avgs;
  }, [matches]);

  const recentCompleted = useMemo(() => {
    const dayAgo = Date.now() - 24 * 60 * 60 * 1000;
    return matches
      .filter(
        (m) =>
          m.status === "completed" &&
          m.score != null &&
          new Date(m.created_at).getTime() >= dayAgo,
      )
      .sort(
        (a, b) =>
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
      );
  }, [matches]);

  const lineages = useMemo(() => {
    const names = new Set(recentCompleted.map((m) => m.policy_name));
    return Array.from(names).sort();
  }, [recentCompleted]);

  const router = useRouter();
  const [filter, setFilter] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  const filtered = useMemo(
    () =>
      filter
        ? recentCompleted.filter((m) => m.policy_name === filter)
        : recentCompleted,
    [recentCompleted, filter],
  );

  // Compute running stats — "up" means the match score beat the policy's
  // overall average (pulling ranking up), "down" means it was below average.
  const stats = useMemo(() => {
    let up = 0;
    let down = 0;
    for (const m of filtered) {
      const avg = policyAvgScores.get(m.policy_name) ?? 0;
      if (m.score! > avg) up++;
      else if (m.score! < avg) down++;
    }
    const avgScore =
      filtered.length > 0
        ? filtered.reduce((s, m) => s + m.score!, 0) / filtered.length
        : 0;
    return { up, down, avgScore };
  }, [filtered, policyAvgScores]);

  const visible = showAll ? filtered : filtered.slice(0, VISIBLE_COUNT);
  const hasMore = filtered.length > VISIBLE_COUNT;

  if (recentCompleted.length === 0) {
    return (
      <div>
        <h2 className="text-foreground mb-3 text-lg font-semibold">
          Last 24 hours
        </h2>
        <p className="text-foreground-muted text-sm">
          No completed matches in the last 24 hours.
        </p>
      </div>
    );
  }

  return (
    <div>
      <h2 className="text-foreground mb-3 text-lg font-semibold">
        Last 24 hours
      </h2>

      {/* Filter pills */}
      {lineages.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-1.5">
          <button
            onClick={() => setFilter(null)}
            className={`rounded-full px-2.5 py-0.5 text-xs transition-colors ${
              filter === null
                ? "bg-foreground text-background"
                : "bg-foreground/5 text-foreground-muted hover:bg-foreground/10"
            }`}
          >
            All
          </button>
          {lineages.map((name) => (
            <button
              key={name}
              onClick={() => setFilter(filter === name ? null : name)}
              className={`rounded-full px-2.5 py-0.5 text-xs transition-colors ${
                filter === name
                  ? "bg-foreground text-background"
                  : "bg-foreground/5 text-foreground-muted hover:bg-foreground/10"
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      )}

      {/* Summary stats */}
      <div className="text-foreground-muted mb-2 flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
        <span>
          {filtered.length} {filtered.length === 1 ? "match" : "matches"}
        </span>
        <span className="text-ink-sage">{stats.up}↑</span>
        <span className="text-ink-terracotta">{stats.down}↓</span>
        <span>avg {formatVoR(stats.avgScore)}</span>
      </div>

      {/* Match list */}
      <div className="relative">
        <div className="space-y-0">
          {visible.map((m) => {
            const avg = policyAvgScores.get(m.policy_name) ?? 0;
            const up = m.score! > avg;
            const down = m.score! < avg;
            const policyHref = policyRoute({
              policyName: m.policy_name,
              version: m.policy_version,
            });
            const fullMatch = matchLookup.get(m.match_id);
            const opponents = fullMatch
              ? fullMatch.players
                  .filter((p) => p.policy.name !== m.policy_name)
                  .map((p) => p.policy.name ?? "unknown")
              : [];
            const episodeHref = fullMatch?.episode_id
              ? episodeRoute(fullMatch.episode_id)
              : null;

            const reportHref = fullMatch?.episode_id
              ? episodeReportRoute(fullMatch.episode_id)
              : null;
            const isLinkedRow = !!episodeHref;

            const sharedContent = (
              <>
                <span
                  className={`w-3 shrink-0 font-bold ${
                    up
                      ? "text-ink-sage"
                      : down
                        ? "text-ink-terracotta"
                        : "text-foreground-muted"
                  }`}
                >
                  {up ? "↑" : down ? "↓" : "–"}
                </span>
                {isLinkedRow ? (
                  <span
                    role="link"
                    className="text-foreground hover:text-ink-navy min-w-0 shrink-0 cursor-pointer text-xs font-medium transition-colors"
                    onClick={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      router.push(policyHref);
                    }}
                  >
                    {m.policy_name}:v{m.policy_version}
                  </span>
                ) : (
                  <Link
                    href={policyHref}
                    className="text-foreground hover:text-ink-navy min-w-0 shrink-0 text-xs font-medium transition-colors"
                  >
                    {m.policy_name}:v{m.policy_version}
                  </Link>
                )}
                <span
                  className={`shrink-0 font-mono font-medium ${
                    up
                      ? "text-ink-sage"
                      : down
                        ? "text-ink-terracotta"
                        : "text-foreground-muted"
                  }`}
                >
                  {formatVoR(m.score!)}
                </span>
                {opponents.length > 0 ? (
                  <span className="text-foreground-muted min-w-0 truncate">
                    vs {opponents.join(", ")}
                  </span>
                ) : m.opponent_count > 0 ? (
                  <span className="text-foreground-muted truncate">
                    vs {m.opponent_count}
                  </span>
                ) : null}
                <span className="text-foreground-muted ml-auto flex shrink-0 items-center gap-1.5">
                  {m.pool_name && (
                    <span className="bg-foreground/5 rounded px-1 py-0.5 font-mono text-[10px]">
                      {m.pool_name}
                    </span>
                  )}
                  {formatTimeAgo(m.created_at)}
                </span>
                {reportHref && isLinkedRow && (
                  <span
                    role="link"
                    className="text-foreground-muted/40 hover:text-foreground group-hover:text-foreground-muted/60 shrink-0 cursor-pointer font-serif text-[9px] italic transition-colors"
                    onClick={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      router.push(reportHref);
                    }}
                  >
                    report
                  </span>
                )}
                {reportHref && !isLinkedRow && (
                  <Link
                    href={reportHref}
                    className="text-foreground-muted/40 hover:text-foreground shrink-0 font-serif text-[9px] italic transition-colors"
                  >
                    report
                  </Link>
                )}
                {isLinkedRow && (
                  <span className="text-foreground-muted/40 group-hover:text-foreground-muted/60 shrink-0 font-serif text-[9px] italic transition-colors">
                    replay &rarr;
                  </span>
                )}
              </>
            );

            return isLinkedRow ? (
              <Link
                key={m.match_id}
                href={episodeHref}
                className="border-border group hover:bg-surface-alt flex items-center gap-2 border-b py-1.5 text-xs no-underline transition-colors last:border-b-0"
              >
                {sharedContent}
              </Link>
            ) : (
              <div
                key={m.match_id}
                className="border-border flex items-center gap-2 border-b py-1.5 text-xs last:border-b-0"
              >
                {sharedContent}
              </div>
            );
          })}
        </div>

        {/* Fade gradient + view more */}
        {hasMore && !showAll && (
          <div className="relative -mt-8 pt-8">
            <div className="pointer-events-none absolute inset-x-0 top-0 h-8 bg-gradient-to-b from-transparent to-[var(--bg,#fffdf4)]" />
            <button
              onClick={() => setShowAll(true)}
              className="text-foreground-muted hover:text-foreground w-full py-1.5 text-center font-serif text-xs italic transition-colors"
            >
              View all {filtered.length} matches &rarr;
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
