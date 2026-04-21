"use client";

import { useState } from "react";

import { Tooltip } from "@observatory/components/Tooltip";

const HISTOGRAM_KEYS = [
  5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95,
];

function resolveVals(
  percentiles: Record<string | number, number>,
): { key: number; value: number }[] {
  return HISTOGRAM_KEYS.map((k) => ({
    key: k,
    value: percentiles[k] ?? percentiles[String(k)],
  })).filter((v): v is { key: number; value: number } => v.value != null);
}

export function PercentileBar({
  percentiles,
}: {
  percentiles: Record<string | number, number>;
}) {
  const vals = resolveVals(percentiles);
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (vals.length < 3) return null;

  const min = Math.min(...vals.map((v) => v.value));
  const max = Math.max(...vals.map((v) => v.value));
  const range = max - min || 1;

  return (
    <Tooltip
      placement="top"
      offsetPx={4}
      render={() => (
        <div className="grid grid-cols-[auto_auto] gap-x-3 gap-y-0 font-mono text-xs">
          {vals.map((v, i) => (
            <div
              key={v.key}
              className={`contents ${hoveredIdx === i ? "font-bold" : ""}`}
            >
              <span className="text-foreground-muted">p{v.key}</span>
              <span className="text-right">{v.value.toFixed(2)}</span>
            </div>
          ))}
        </div>
      )}
    >
      <span className="inline-flex items-end gap-px" style={{ height: 16 }}>
        {vals.map((v, i) => {
          const h = Math.max(2, ((v.value - min) / range) * 14);
          return (
            <span
              key={v.key}
              className={`w-[3px] rounded-t-[1px] transition-colors ${
                hoveredIdx === i ? "bg-ink-navy" : "bg-foreground/25"
              }`}
              style={{ height: h }}
              onMouseEnter={() => setHoveredIdx(i)}
              onMouseLeave={() => setHoveredIdx(null)}
            />
          );
        })}
      </span>
    </Tooltip>
  );
}
