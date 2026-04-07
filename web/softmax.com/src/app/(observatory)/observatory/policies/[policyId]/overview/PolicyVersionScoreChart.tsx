"use client";

import clsx from "clsx";
import HighchartsReact from "highcharts-react-official";
import Highcharts from "highcharts/esm/highcharts.js";
import { FC, useMemo, useState } from "react";

import type { PolicyVersionScore } from "@observatory/lib/api";

const SERIES_COLORS = [
  "#3b82f6", // blue
  "#ef4444", // red
  "#22c55e", // green
  "#f59e0b", // amber
  "#8b5cf6", // violet
  "#ec4899", // pink
  "#06b6d4", // cyan
  "#f97316", // orange
];

type PolicyVersionScoreChartProps = {
  scores: PolicyVersionScore[];
};

export const PolicyVersionScoreChart: FC<PolicyVersionScoreChartProps> = ({
  scores,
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

  const colorIdx = seriesKeys.findIndex((k) => k.label === selected);

  const chartOptions = useMemo<Highcharts.Options>(() => {
    const points = [...filtered].sort((a, b) => a.version - b.version);
    const color = SERIES_COLORS[Math.max(0, colorIdx) % SERIES_COLORS.length];

    return {
      chart: {
        height: 360,
        backgroundColor: "transparent",
        style: { fontFamily: "inherit" },
      },
      title: { text: undefined },
      xAxis: {
        title: { text: "Policy", style: { color: "var(--fg-muted)" } },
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
        title: { text: "Avg Score", style: { color: "var(--fg-muted)" } },
        labels: { style: { color: "var(--fg-muted)" } },
        gridLineColor: "var(--border)",
      },
      tooltip: {
        shared: false,
        useHTML: true,
        backgroundColor: "var(--surface)",
        borderColor: "var(--border)",
        style: { color: "var(--fg)" },
        formatter() {
          const c = this.options.custom as
            | {
                seasonName: string;
                poolName: string;
                matchCount: number;
                stddev: number | null;
              }
            | undefined;
          if (!c) return false;
          const stddevStr =
            c.stddev != null
              ? ` <span style="opacity:0.6">\u00b1${c.stddev.toFixed(1)}</span>`
              : "";
          return `
            <div style="padding:4px 2px;font-size:12px;">
              <b>${c.seasonName}</b> (${c.poolName})<br/>
              v${this.x}: <b>${this.y?.toFixed(1)}${stddevStr}</b><br/>
              <span style="opacity:0.6">${c.matchCount} matches</span>
            </div>
          `;
        },
      },
      legend: { enabled: false },
      credits: { enabled: false },
      plotOptions: {
        scatter: { animation: false },
      },
      series: [
        {
          type: "scatter",
          name: selected,
          color,
          lineWidth: 0,
          marker: { enabled: true, radius: 4 },
          data: points.map((p) => ({
            x: p.version,
            y: p.score,
            custom: {
              seasonName: p.season_name,
              poolName: p.pool_name,
              matchCount: p.match_count,
              stddev: p.score_stddev,
            },
          })),
        },
      ],
    };
  }, [filtered, selected, colorIdx]);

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
                  ? "border-blue-400 bg-blue-200 text-blue-800 dark:border-blue-700 dark:bg-blue-900 dark:text-blue-200"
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
