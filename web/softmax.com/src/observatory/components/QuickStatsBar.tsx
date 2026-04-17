"use client";

import React from "react";
import type {
  MyDashboardResponse,
  RecentMatchSummary,
} from "@observatory/lib/api";
import { formatVoRShort as formatVoR } from "@observatory/utils/formatVoR";
import { AnimatedValue } from "./AnimatedValue";

export function QuickStatsBar({
  dashboard,
  currentVersionRank,
  recentMatches,
  liveSeasonNames,
}: {
  dashboard: MyDashboardResponse;
  currentVersionRank?: { rank: number; total: number } | null;
  recentMatches?: RecentMatchSummary[];
  liveSeasonNames?: Set<string>;
}) {
  const { stats } = dashboard;

  // Best VoR from live seasons (or non-retired if liveSeasonNames not provided)
  let bestVoR: { score: number; season: string } | null = null;
  for (const policy of dashboard.policies) {
    for (const season of policy.seasons) {
      if (season.retired) continue;
      if (liveSeasonNames && !liveSeasonNames.has(season.season_name)) continue;
      if (
        season.score != null &&
        (bestVoR == null || season.score > bestVoR.score)
      ) {
        bestVoR = { score: season.score, season: season.season_name };
      }
    }
  }

  // Avg VoR from recent completed matches (prefer enriched data if available)
  const matchSource = recentMatches ?? dashboard.recent_matches;
  const completedMatches = matchSource.filter(
    (m) => m.status === "completed" && m.score != null,
  );
  const avgVoR =
    completedMatches.length > 0
      ? completedMatches.reduce((sum, m) => sum + (m.score ?? 0), 0) /
        completedMatches.length
      : null;

  const parts: React.ReactNode[] = [];

  if (currentVersionRank) {
    const { rank, total } = currentVersionRank;
    const rankNode = (
      <>
        <span className="text-accent-strong">
          #<AnimatedValue value={rank} />
        </span>
        {total > 0 && (
          <>
            {" "}
            of <AnimatedValue value={total} />
          </>
        )}
        {total > 1 && (
          <>
            {" "}
            (top <AnimatedValue value={Math.round((rank / total) * 100)} />
            %)
          </>
        )}
      </>
    );
    parts.push(rankNode);
  }

  if (bestVoR != null) {
    const vorDirection =
      bestVoR.score > 0 ? "improve" : bestVoR.score < 0 ? "decline" : "neutral";
    parts.push(
      <>
        peak VoR{" "}
        <AnimatedValue
          value={formatVoR(bestVoR.score)}
          direction={vorDirection}
        />
      </>,
    );
  }

  if (stats.total_matches_played > 0) {
    parts.push(
      <>
        <AnimatedValue value={stats.total_matches_played} /> matches
      </>,
    );
  }

  if (avgVoR != null) {
    const avgDirection =
      avgVoR > 0 ? "improve" : avgVoR < 0 ? "decline" : "neutral";
    parts.push(
      <>
        avg <AnimatedValue value={formatVoR(avgVoR)} direction={avgDirection} />{" "}
        per match
      </>,
    );
  }

  if (parts.length === 0) {
    return null;
  }

  return (
    <p className="text-foreground-muted text-sm font-medium tracking-wide">
      {parts.map((part, i) => (
        <React.Fragment key={i}>
          {i > 0 && "  \u00b7  "}
          {part}
        </React.Fragment>
      ))}
    </p>
  );
}
