"use client";

import HighchartsReact from "highcharts-react-official";
import Highcharts from "highcharts/esm/highcharts.js";
import { useMemo, useState } from "react";

import type {
  LeaderboardEntry,
  SeasonMatchSummary,
  VoRTimeSeriesResponse,
} from "@observatory/lib/api";
import { formatVoR } from "@observatory/utils/formatVoR";

/** N-point rolling average over (x, y) points sorted by x. Edge-padded: uses smaller symmetric windows at edges so no points are dropped. */
function rollingAverage(
  points: { x: number; y: number; version?: number }[],
  window = 5,
): { x: number; y: number; version?: number }[] {
  if (points.length < 2) return [];
  const half = Math.floor(window / 2);
  const result: { x: number; y: number; version?: number }[] = [];
  for (let i = 0; i < points.length; i++) {
    const start = Math.max(0, i - half);
    const end = Math.min(points.length, i + half + 1);
    const slice = points.slice(start, end);
    const avgY = slice.reduce((s, p) => s + p.y, 0) / slice.length;
    result.push({ x: points[i].x, y: avgY, version: points[i].version });
  }
  return result;
}

type LineageData = {
  name: string;
  points: { x: number; y: number; version?: number }[];
};

function buildLineageDataFromTimeSeries(
  ts: VoRTimeSeriesResponse,
): Map<string, LineageData> {
  const raw = new Map<string, { x: number; y: number; version?: number }[]>();
  for (const pt of ts.points) {
    const arr = raw.get(pt.policy_name) ?? [];
    arr.push({
      x: new Date(pt.timestamp).getTime(),
      y: pt.score,
      version: pt.policy_version,
    });
    raw.set(pt.policy_name, arr);
  }
  const result = new Map<string, LineageData>();
  for (const [name, points] of raw) {
    points.sort((a, b) => a.x - b.x);
    result.set(name, { name, points });
  }
  return result;
}

function buildLineageDataFromMatches(
  matches: SeasonMatchSummary[],
): Map<string, LineageData> {
  const raw = new Map<
    string,
    { time: number; score: number; version: number | null }[]
  >();
  for (const m of matches) {
    if (m.status !== "completed") continue;
    const time = new Date(m.created_at).getTime();
    for (const player of m.players) {
      if (player.score == null || !player.policy.name) continue;
      const name = player.policy.name;
      const entries = raw.get(name) ?? [];
      entries.push({
        time,
        score: player.score,
        version: player.policy.version,
      });
      raw.set(name, entries);
    }
  }

  const result = new Map<string, LineageData>();
  for (const [name, entries] of raw) {
    entries.sort((a, b) => a.time - b.time);
    const points = entries.map((e) => ({
      x: e.time,
      y: e.score,
      version: e.version ?? undefined,
    }));
    result.set(name, { name, points });
  }

  return result;
}

/** Community average: rolling avg of all non-user scores over time */
function computeAverageLine(
  allLineages: Map<string, LineageData>,
  excludeNames: Set<string>,
): { x: number; y: number }[] {
  const allScores: { x: number; y: number }[] = [];
  for (const [name, ld] of allLineages) {
    if (excludeNames.has(name)) continue;
    allScores.push(...ld.points);
  }
  if (allScores.length < 5) return [];
  allScores.sort((a, b) => a.x - b.x);
  return rollingAverage(
    allScores,
    Math.min(45, Math.floor(allScores.length / 3)),
  );
}

type TimeRange = "6h" | "24h" | "7d" | "30d" | "all";

const TIME_RANGES: { key: TimeRange; label: string; ms: number }[] = [
  { key: "6h", label: "6h", ms: 6 * 3600_000 },
  { key: "24h", label: "24h", ms: 24 * 3600_000 },
  { key: "7d", label: "7d", ms: 7 * 86400_000 },
  { key: "30d", label: "30d", ms: 30 * 86400_000 },
  { key: "all", label: "All", ms: Infinity },
];

export function VoRGrowthChart({
  allMatches = [],
  vorTimeSeries,
  userPolicyNames,
  communityStats,
  leaderboard = [],
}: {
  allMatches?: SeasonMatchSummary[];
  vorTimeSeries?: VoRTimeSeriesResponse | null;
  userPolicyNames: Set<string>;
  communityStats?: { median: number; top10Pct: number } | null;
  leaderboard?: LeaderboardEntry[];
}) {
  const allLineages = useMemo(
    () =>
      vorTimeSeries && vorTimeSeries.points.length > 0
        ? buildLineageDataFromTimeSeries(vorTimeSeries)
        : buildLineageDataFromMatches(allMatches),
    [vorTimeSeries, allMatches],
  );

  const userDataSpan = useMemo(() => {
    let earliest = Infinity;
    let latest = 0;
    for (const [name, ld] of allLineages) {
      if (!userPolicyNames.has(name)) continue;
      for (const p of ld.points) {
        if (p.x < earliest) earliest = p.x;
        if (p.x > latest) latest = p.x;
      }
    }
    return { earliest, latest, span: latest - earliest };
  }, [allLineages, userPolicyNames]);

  // Compute trend direction (up/down/flat) for each timeframe
  const trends = useMemo(() => {
    const userPoints: { x: number; y: number }[] = [];
    for (const [name, ld] of allLineages) {
      if (userPolicyNames.has(name)) userPoints.push(...ld.points);
    }
    if (userPoints.length < 4)
      return new Map<TimeRange, "up" | "down" | "flat">();
    userPoints.sort((a, b) => a.x - b.x);

    const now = Date.now();
    const result = new Map<TimeRange, "up" | "down" | "flat">();
    for (const r of TIME_RANGES) {
      const start = r.ms === Infinity ? userDataSpan.earliest : now - r.ms;
      const end = r.ms === Infinity ? userDataSpan.latest : now;
      const inRange = userPoints.filter((p) => p.x >= start && p.x <= end);
      if (inRange.length < 4) continue;
      const mid = Math.floor(inRange.length / 2);
      const firstHalf = inRange.slice(0, mid);
      const secondHalf = inRange.slice(mid);
      const avgFirst =
        firstHalf.reduce((s, p) => s + p.y, 0) / firstHalf.length;
      const avgSecond =
        secondHalf.reduce((s, p) => s + p.y, 0) / secondHalf.length;
      const diff = avgSecond - avgFirst;
      result.set(r.key, diff > 0.15 ? "up" : diff < -0.15 ? "down" : "flat");
    }
    return result;
  }, [allLineages, userPolicyNames, userDataSpan]);

  const [timeRange, setTimeRange] = useState<TimeRange>("24h");
  const [selectedLine, setSelectedLine] = useState<string | null>(null);

  const options = useMemo(() => {
    if (allLineages.size === 0) return null;

    const userLineages: LineageData[] = [];
    for (const [name, ld] of allLineages) {
      if (userPolicyNames.has(name)) userLineages.push(ld);
    }
    if (userLineages.length === 0) return null;

    const currentLineage = userLineages.reduce((best, ld) =>
      ld.points.length > best.points.length ? ld : best,
    );

    // Chart span scoped to the displayed lineage (not all lineages).
    // This prevents blank space when multiple lineages have different time ranges.
    const chartSpan = {
      earliest: currentLineage.points[0]?.x ?? 0,
      latest: currentLineage.points[currentLineage.points.length - 1]?.x ?? 0,
    };

    // #1 player from leaderboard
    const topPlayer = leaderboard.length > 0 ? leaderboard[0] : null;
    const topPlayerName = topPlayer?.policy.name ?? null;
    const topPlayerLineage =
      topPlayerName && !userPolicyNames.has(topPlayerName)
        ? (allLineages.get(topPlayerName) ?? null)
        : null;

    // Time-shift the #1 player's lineage so both trajectories start at the same point.
    // This lets the user compare "where I am now" vs "where #1 was at this same stage."
    // Points beyond the user's current span show "your future" trajectory.
    let shiftedTopPlayerLineage: LineageData | null = null;
    if (topPlayerLineage && topPlayerLineage.points.length >= 2) {
      const topStart = topPlayerLineage.points[0].x;
      const timeShift = chartSpan.earliest - topStart;
      shiftedTopPlayerLineage = {
        name: topPlayerLineage.name,
        points: topPlayerLineage.points.map((p) => ({
          ...p,
          x: p.x + timeShift,
        })),
      };
    }

    const avgLine = computeAverageLine(allLineages, userPolicyNames);

    // Time range bounds — "All" shows exactly the charted lineage's span.
    // The shifted #1 line is clipped to the same window for a direct comparison.
    const now = Date.now();
    const rangeConfig = TIME_RANGES.find((r) => r.key === timeRange)!;
    const xMin =
      rangeConfig.ms === Infinity ? chartSpan.earliest : now - rangeConfig.ms;
    const xMax = rangeConfig.ms === Infinity ? chartSpan.latest : now;

    // Y-axis bounds from visible data
    let minScore = 0;
    let maxScore = 0;
    const updateBounds = (pts: { x: number; y: number }[]) => {
      for (const p of pts) {
        if (p.x >= xMin && p.x <= xMax) {
          minScore = Math.min(minScore, p.y);
          maxScore = Math.max(maxScore, p.y);
        }
      }
    };

    for (const ld of userLineages) updateBounds(ld.points);
    if (shiftedTopPlayerLineage) updateBounds(shiftedTopPlayerLineage.points);
    if (avgLine.length > 0) updateBounds(avgLine);

    if (communityStats) {
      minScore = Math.min(minScore, communityStats.median);
      maxScore = Math.max(maxScore, communityStats.top10Pct);
    }

    const range = maxScore - minScore;
    const padding = Math.max(range * 0.05, 0.2);

    const series: Highcharts.SeriesOptionsType[] = [];

    // Selection model: one line is "active" (bold, hoverable), others dim.
    // Controlled via custom buttons outside the chart — Highcharts legend disabled.
    const effectiveSelected = selectedLine ?? currentLineage.name;
    const isActive = (name: string) => effectiveSelected === name;

    // --- Community average (denser short-dot, darker) ---
    const communityAvgName = "Community avg";
    if (avgLine.length >= 2) {
      const active = isActive(communityAvgName);
      series.push({
        type: "spline" as const,
        name: communityAvgName,
        data: avgLine,
        color: active
          ? "rgba(156, 163, 175, 0.7)"
          : "rgba(156, 163, 175, 0.35)",
        lineWidth: active ? 1.5 : 1,
        dashStyle: "ShortDot" as Highcharts.DashStyleValue,
        marker: { enabled: false },
        enableMouseTracking: active,
        zIndex: 1,
      });
    }

    // --- #1 trajectory (gold, time-shifted to align starts) ---
    let topSeriesName: string | null = null;
    if (shiftedTopPlayerLineage && shiftedTopPlayerLineage.points.length >= 2) {
      const topWindow = Math.max(
        15,
        Math.min(45, Math.floor(shiftedTopPlayerLineage.points.length / 3)),
      );
      const topTrend = rollingAverage(
        shiftedTopPlayerLineage.points,
        topWindow,
      );
      topSeriesName = `#1 (${shiftedTopPlayerLineage.name})`;
      if (topTrend.length >= 2) {
        const active = isActive(topSeriesName);
        series.push({
          type: "spline" as const,
          name: topSeriesName,
          data: topTrend,
          color: active ? "var(--ink-gold)" : "rgba(212, 168, 83, 0.4)",
          lineWidth: active ? 1.5 : 1,
          marker: { enabled: false },
          enableMouseTracking: active,
          zIndex: 2,
          states: { hover: { lineWidth: 2 } },
        });
      }
    }

    // --- Current lineage: rolling average only (no scatter) ---
    const userWindow = Math.max(
      15,
      Math.min(45, Math.floor(currentLineage.points.length / 3)),
    );
    const trend = rollingAverage(currentLineage.points, userWindow);
    if (trend.length >= 2) {
      const active = isActive(currentLineage.name);
      series.push({
        type: "spline" as const,
        name: currentLineage.name,
        data: trend,
        color: active ? "var(--ink-navy)" : "rgba(26, 56, 117, 0.35)",
        lineWidth: active ? 2.5 : 1,
        marker: { enabled: false },
        enableMouseTracking: active,
        zIndex: 5,
        states: { hover: { lineWidth: 3 } },
      });
    }

    // Collect available line names + colors for the custom legend
    const lineEntries: { name: string; color: string }[] = [];
    lineEntries.push({ name: currentLineage.name, color: "var(--ink-navy)" });
    if (topSeriesName)
      lineEntries.push({ name: topSeriesName, color: "var(--ink-gold)" });
    if (avgLine.length >= 2)
      lineEntries.push({
        name: communityAvgName,
        color: "rgba(156, 163, 175, 0.7)",
      });

    // Y-axis reference plotLines
    const yPlotLines: Highcharts.YAxisPlotLinesOptions[] = [
      {
        value: 0,
        color: "var(--border-strong)",
        width: 1,
        dashStyle: "Dash" as Highcharts.DashStyleValue,
        zIndex: 3,
      },
    ];

    if (communityStats) {
      yPlotLines.push({
        value: communityStats.median,
        color: "rgba(156, 163, 175, 0.4)",
        width: 1,
        dashStyle: "Dot" as Highcharts.DashStyleValue,
        zIndex: 2,
        label: {
          text: "median",
          align: "right" as const,
          x: -4,
          style: { color: "rgba(156, 163, 175, 0.6)", fontSize: "9px" },
        },
      });
    }

    const chartOptions = {
      chart: {
        height: 160,
        backgroundColor: "transparent",
        style: { fontFamily: "'Merriweather Sans', sans-serif" },
        spacingTop: 4,
        spacingBottom: 4,
        spacingLeft: 0,
        spacingRight: 4,
        zoomType: "x" as const,
        resetZoomButton: {
          theme: {
            fill: "var(--bg)",
            stroke: "var(--border)",
            style: { color: "var(--fg-muted)", fontSize: "9px" },
          },
          position: { align: "right" as const, y: -4 },
        },
      },
      title: { text: undefined },
      xAxis: {
        type: "datetime" as const,
        min: xMin,
        max: xMax,
        lineColor: "var(--border)",
        tickColor: "var(--border)",
        labels: {
          style: { color: "var(--fg-muted)", fontSize: "9px" },
          formatter(this: Highcharts.AxisLabelsFormatterContextObject) {
            if (rangeConfig.ms === Infinity) {
              // "All" mode: show relative time from start
              const elapsed = (this.value as number) - chartSpan.earliest;
              const days = elapsed / 86400_000;
              if (days < 1) {
                const hours = Math.round(elapsed / 3600_000);
                return `${hours}h`;
              }
              return `Day ${Math.round(days)}`;
            }
            return Highcharts.dateFormat("%b %d %H:%M", this.value as number);
          },
        },
        gridLineWidth: 0,
      },
      yAxis: {
        title: { text: undefined },
        lineColor: "var(--border)",
        gridLineColor: "var(--border-subtle)",
        gridLineWidth: 1,
        gridLineDashStyle: "Dot" as Highcharts.DashStyleValue,
        min: minScore - padding,
        max: maxScore + padding,
        startOnTick: false,
        endOnTick: false,
        labels: {
          style: { color: "var(--fg-muted)", fontSize: "9px" },
          formatter(this: Highcharts.AxisLabelsFormatterContextObject) {
            return formatVoR(this.value as number);
          },
        },
        plotLines: yPlotLines,
      },
      tooltip: {
        shared: false,
        formatter(this: Highcharts.Point) {
          const vor = formatVoR(this.y as number);
          const v = (this.options as Record<string, unknown>).version;
          const vLabel = v != null ? ` v${v}` : "";
          let date: string;
          if (rangeConfig.ms === Infinity) {
            // "All" mode: relative time for all lines
            const elapsed = (this.x as number) - chartSpan.earliest;
            const days = elapsed / 86400_000;
            date =
              days < 1
                ? `${Math.round(elapsed / 3600_000)}h`
                : `Day ${Math.round(days)}`;
          } else {
            date = Highcharts.dateFormat("%b %d %H:%M", this.x as number);
          }
          return `<b>${this.series.name}${vLabel}</b><br/>${date}: <b>${vor}</b>`;
        },
      },
      legend: { enabled: false },
      credits: { enabled: false },
      series,
    } as Highcharts.Options;

    return { chartOptions, lineEntries, effectiveSelected };
  }, [
    allLineages,
    userPolicyNames,
    communityStats,
    leaderboard,
    timeRange,
    userDataSpan,
    selectedLine,
  ]);

  if (!options) return null;

  const { chartOptions, lineEntries, effectiveSelected } = options;

  return (
    <div>
      {/* Timeframe selector */}
      <div className="mb-1 flex items-center gap-1">
        {TIME_RANGES.map((r) => {
          const trend = trends.get(r.key);
          const arrow =
            trend === "up"
              ? "↑"
              : trend === "down"
                ? "↓"
                : trend === "flat"
                  ? "→"
                  : null;
          const arrowColor =
            trend === "up"
              ? "text-ink-sage"
              : trend === "down"
                ? "text-ink-terracotta"
                : "text-foreground-muted/50";
          return (
            <button
              key={r.key}
              onClick={() => setTimeRange(r.key)}
              className={`flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-medium transition-colors ${
                timeRange === r.key
                  ? "bg-foreground text-background"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              {r.label}
              {arrow && (
                <span
                  className={`text-[9px] leading-none ${timeRange === r.key ? "" : arrowColor}`}
                >
                  {arrow}
                </span>
              )}
            </button>
          );
        })}
        <span className="text-foreground-muted/60 ml-auto font-serif text-[9px] italic">
          click + drag to zoom
        </span>
      </div>
      <HighchartsReact highcharts={Highcharts} options={chartOptions} />
      {/* Custom line selector — click to highlight a line and enable its tooltips */}
      {lineEntries.length > 1 && (
        <div className="mt-1 flex flex-wrap items-center gap-2">
          {lineEntries.map((entry) => {
            const active = effectiveSelected === entry.name;
            return (
              <button
                key={entry.name}
                onClick={() => setSelectedLine(active ? null : entry.name)}
                className={`flex items-center gap-1.5 rounded px-1.5 py-0.5 text-[10px] transition-colors ${
                  active
                    ? "text-foreground font-medium"
                    : "text-foreground-muted/50 hover:text-foreground-muted"
                }`}
              >
                <span
                  className="inline-block h-[2px] w-3 rounded-full"
                  style={{
                    backgroundColor: entry.color,
                    opacity: active ? 1 : 0.35,
                  }}
                />
                {entry.name}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
