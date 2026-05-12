"use client";

import clsx from "clsx";

import type {
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { policyVersionDetailHref } from "../shared";

const LIVE_XP_STATUSES = new Set(["pending", "submitted", "running"]);

type VersionSparklineRow = {
  policyName: string;
  versions: V2PolicyVersionRow[];
  xpRequests: V2EpisodeRequestRow[];
};

type VersionScorePoint = {
  policyVersionId: string;
  version: number;
  score: number;
  sampleCount: number;
};

function averageScoresByVersion(row: VersionSparklineRow): VersionScorePoint[] {
  return row.versions
    .map((version) => {
      const scores = row.xpRequests.flatMap((request) =>
        request.scores
          .filter(
            (score) => score.policy_version_id === version.policy_version_id,
          )
          .map((score) => score.score),
      );
      if (scores.length === 0) return null;
      return {
        policyVersionId: version.policy_version_id,
        version: version.version,
        score: scores.reduce((sum, score) => sum + score, 0) / scores.length,
        sampleCount: scores.length,
      };
    })
    .filter((point): point is VersionScorePoint => !!point)
    .sort((a, b) => a.version - b.version);
}

export function VersionSparkline({ row }: { row: VersionSparklineRow }) {
  const points = averageScoresByVersion(row);
  const liveVersionIds = new Set(
    row.xpRequests.flatMap((request) => {
      if (!LIVE_XP_STATUSES.has(request.status)) return [];
      return [
        ...request.policy_version_ids,
        ...request.participants.map(
          (participant) => participant.policy_version_id,
        ),
      ];
    }),
  );

  if (points.length < 2) {
    return (
      <span className="text-[12px] text-[var(--fg-muted)]">
        {row.versions.length} version{row.versions.length === 1 ? "" : "s"}
      </span>
    );
  }

  const width = 112;
  const height = 28;
  const pad = 2;
  let min = points[0].score;
  let max = points[0].score;
  for (const point of points.slice(1)) {
    min = Math.min(min, point.score);
    max = Math.max(max, point.score);
  }
  const range = max - min || 1;
  const coordinates = points.map((point, index) => {
    const x =
      pad + (index / Math.max(points.length - 1, 1)) * (width - pad * 2);
    const y = height - pad - ((point.score - min) / range) * (height - pad * 2);
    return { ...point, x, y };
  });
  const path = coordinates
    .map(
      (point, index) =>
        `${index === 0 ? "M" : "L"}${point.x.toFixed(1)},${point.y.toFixed(1)}`,
    )
    .join(" ");

  const delta = points[points.length - 1].score - points[0].score;

  return (
    <div className="flex items-center gap-2">
      <div className="relative" style={{ width, height }}>
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          aria-hidden="true"
        >
          <path
            d={path}
            fill="none"
            stroke="var(--accent-strong)"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.5"
          />
        </svg>
        {coordinates.map((point, index) => {
          const xPercent = (point.x / width) * 100;
          const isLivePoint = liveVersionIds.has(point.policyVersionId);
          return (
            <a
              key={point.policyVersionId}
              href={policyVersionDetailHref(point.policyVersionId)}
              aria-label={`${row.policyName} v${point.version} averaged ${point.score.toFixed(
                2,
              )} across ${point.sampleCount} scored experience${
                point.sampleCount === 1 ? "" : "s"
              }`}
              className="group absolute flex h-5 w-5 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full focus-visible:outline-none"
              style={{
                left: `${xPercent}%`,
                top: point.y,
              }}
            >
              <span
                className={clsx(
                  "pointer-events-none absolute bottom-full z-10 mb-1.5 hidden min-w-max rounded-[3px] border border-[var(--border)] bg-[var(--surface)] px-2 py-1.5 text-left text-[11px] text-[var(--fg)] shadow-lg group-hover:block group-focus-visible:block",
                  xPercent < 16
                    ? "left-0"
                    : xPercent > 84
                      ? "right-0"
                      : "left-1/2 -translate-x-1/2",
                )}
              >
                <span className="block font-semibold tabular-nums">
                  v{point.version} · {point.score.toFixed(2)}
                </span>
                <span className="block text-[var(--fg-muted)]">
                  {point.sampleCount} scored experience
                  {point.sampleCount === 1 ? "" : "s"}
                </span>
              </span>
              <span
                className={clsx(
                  "block rounded-full border border-[var(--accent-strong)] bg-[var(--surface)] transition-all group-hover:bg-[var(--accent-strong)] group-hover:opacity-100 group-focus-visible:bg-[var(--accent-strong)] group-focus-visible:opacity-100",
                  index === coordinates.length - 1
                    ? "h-2 w-2 opacity-100"
                    : "h-2 w-2 opacity-0",
                  isLivePoint ? "sparkline-live-point" : "",
                )}
              />
            </a>
          );
        })}
      </div>
      <span className="text-[11px] text-[var(--fg-muted)] tabular-nums">
        {delta >= 0 ? "+" : ""}
        {delta.toFixed(1)}
      </span>
    </div>
  );
}
