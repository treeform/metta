"use client";

import "highcharts/esm/highcharts-more.js";

import clsx from "clsx";
import HighchartsReact from "highcharts-react-official";
import Highcharts from "highcharts/esm/highcharts.js";
import { FC, useMemo, useState } from "react";

import type { PolicyVersionScore } from "@observatory/lib/api";
import { formatVoR } from "@observatory/utils/formatVoR";

type PolicyVersionScoreChartProps = {
  scores: PolicyVersionScore[];
  communityScores?: number[];
};

export const PolicyVersionScoreChart: FC<PolicyVersionScoreChartProps> = ({
  scores,
  communityScores,
}) => {
  const seriesKeys = useMemo(() => {
    const seen = new Set<string>();
    const keys: { season: string; pool: string; label: string }[] = [];
    for (const s of scores) {
      const label = `${s.season_name} / ${s.pool_name}`;
      if (!seen.has(label)) {
        seen.add(label);
        keys.push({ season: s.season_name, pool: s.pool_name, label });
      }
    }
    return keys.sort((a, b) => a.label.localeCompare(b.label));
  }, [scores]);

  const [selected, setSelected] = useState<string>(
    () => seriesKeys[0]?.label ?? "",
  );

  const filtered = useMemo(
    () =>
      scores.filter((s) => `${s.season_name} / ${s.pool_name}` === selected),
    [scores, selected],
  );

  const communityStats = useMemo(() => {
    if (!communityScores || communityScores.length === 0) return null;
    const sorted = [...communityScores].sort((a, b) => a - b);
    const p25 = sorted[Math.floor(sorted.length * 0.25)];
    const median = sorted[Math.floor(sorted.length * 0.5)];
    const p75 = sorted[Math.floor(sorted.length * 0.75)];
    return { p25, median, p75 };
  }, [communityScores]);

  const chartOptions = useMemo<Highcharts.Options>(() => {
    const points = [...filtered].sort((a, b) => a.version - b.version);

    // Build range data (score ± stddev) and scatter data
    const rangeData: { x: number; low: number; high: number }[] = [];
    const scatterData: {
      x: number;
      y: number;
      custom: { matchCount: number; stddev: number | null };
    }[] = [];
    const trendData: { x: number; y: number }[] = [];

    for (const p of points) {
      const std = p.score_stddev ?? 0;
      scatterData.push({
        x: p.version,
        y: p.score,
        custom: { matchCount: p.match_count, stddev: p.score_stddev },
      });
      trendData.push({ x: p.version, y: p.score });

      if (std > 0 && p.match_count > 1) {
        rangeData.push({
          x: p.version,
          low: p.score - std,
          high: p.score + std,
        });
      }
    }

    const series: Highcharts.SeriesOptionsType[] = [];

    // Stddev range band
    if (rangeData.length > 0) {
      series.push({
        type: "columnrange" as const,
        name: "±1σ range",
        data: rangeData,
        color: "rgba(133, 158, 190, 0.25)",
        borderWidth: 0,
        pointWidth: 12,
        enableMouseTracking: false,
        zIndex: 1,
      });
    }

    // Score dots
    series.push({
      type: "scatter" as const,
      name: "VoR",
      data: scatterData,
      color: "var(--ink-navy)",
      marker: { radius: 5, symbol: "circle" },
      zIndex: 3,
    });

    // Trendline through medians
    if (trendData.length >= 2) {
      series.push({
        type: "line" as const,
        name: "Trend",
        data: trendData,
        color: "rgba(110, 128, 80, 0.4)",
        lineWidth: 2,
        dashStyle: "ShortDash" as Highcharts.DashStyleValue,
        marker: { enabled: false },
        enableMouseTracking: false,
        showInLegend: false,
        zIndex: 2,
      });
    }

    return {
      chart: {
        height: 360,
        backgroundColor: "transparent",
        style: { fontFamily: "inherit" },
      },
      title: { text: undefined },
      xAxis: {
        title: { text: "Version", style: { color: "var(--fg-muted)" } },
        allowDecimals: false,
        labels: {
          style: { color: "var(--fg-muted)" },
          formatter() {
            return `v${this.value}`;
          },
        },
        gridLineColor: "var(--border)",
      },
      yAxis: {
        title: { text: "VoR", style: { color: "var(--fg-muted)" } },
        labels: {
          style: { color: "var(--fg-muted)" },
          formatter(this: Highcharts.AxisLabelsFormatterContextObject) {
            return formatVoR(this.value as number);
          },
        },
        gridLineColor: "var(--border-subtle)",
        gridLineDashStyle: "Dot" as Highcharts.DashStyleValue,
        plotLines: [
          {
            value: 0,
            color: "var(--border-strong)",
            width: 1.5,
            dashStyle: "Dash" as Highcharts.DashStyleValue,
            zIndex: 3,
          },
          ...(communityStats
            ? [
                {
                  value: communityStats.median,
                  color: "rgba(110, 128, 80, 0.5)",
                  width: 1.5,
                  dashStyle: "ShortDash" as Highcharts.DashStyleValue,
                  zIndex: 2,
                  label: {
                    text: "Median",
                    align: "right" as const,
                    style: { color: "var(--ink-sage)", fontSize: "10px" },
                  },
                },
                {
                  value: communityStats.p25,
                  color: "rgba(110, 128, 80, 0.25)",
                  width: 1,
                  dashStyle: "Dot" as Highcharts.DashStyleValue,
                  zIndex: 1,
                  label: {
                    text: "P25",
                    align: "right" as const,
                    style: {
                      color: "var(--ink-sage)",
                      fontSize: "9px",
                      opacity: 0.6,
                    },
                  },
                },
                {
                  value: communityStats.p75,
                  color: "rgba(110, 128, 80, 0.25)",
                  width: 1,
                  dashStyle: "Dot" as Highcharts.DashStyleValue,
                  zIndex: 1,
                  label: {
                    text: "P75",
                    align: "right" as const,
                    style: {
                      color: "var(--ink-sage)",
                      fontSize: "9px",
                      opacity: 0.6,
                    },
                  },
                },
              ]
            : []),
        ],
      },
      tooltip: {
        shared: false,
        useHTML: true,
        backgroundColor: "var(--surface)",
        borderColor: "var(--border)",
        style: { color: "var(--fg)" },
        formatter() {
          const c = this.options.custom as
            | { matchCount: number; stddev: number | null }
            | undefined;
          if (!c) return false;
          const stddevStr =
            c.stddev != null
              ? ` <span style="opacity:0.6">\u00b1${c.stddev.toFixed(2)}</span>`
              : "";
          return `
            <div style="padding:4px 2px;font-size:12px;">
              v${this.x}: <b>${formatVoR(this.y as number)}${stddevStr}</b><br/>
              <span style="opacity:0.6">${c.matchCount} matches</span>
            </div>
          `;
        },
      },
      legend: {
        enabled: rangeData.length > 0,
        itemStyle: { color: "var(--fg-muted)", fontSize: "11px" },
      },
      credits: { enabled: false },
      series,
    };
  }, [filtered, communityStats]);

  if (scores.length === 0) {
    return (
      <p className="text-foreground-muted text-sm">
        No scored matches across versions yet.
      </p>
    );
  }

  return (
    <div>
      {seriesKeys.length > 1 && (
        <div className="mb-3 flex items-center gap-2">
          {seriesKeys.map((k) => (
            <button
              key={k.label}
              onClick={() => setSelected(k.label)}
              className={clsx(
                "rounded-full border px-4 py-1.5 text-sm font-medium transition-colors",
                selected === k.label
                  ? "border-ink-navy bg-ink-navy/10 text-ink-navy"
                  : "border-border-strong text-foreground-subtle hover:bg-surface-alt hover:text-foreground",
              )}
            >
              {k.label}
            </button>
          ))}
        </div>
      )}
      <HighchartsReact highcharts={Highcharts} options={chartOptions} />
    </div>
  );
};
