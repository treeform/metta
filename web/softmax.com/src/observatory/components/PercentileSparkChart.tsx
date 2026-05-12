"use client";

import clsx from "clsx";
import { useState } from "react";

import { Tooltip } from "./Tooltip";

export function PercentileSparkChart({
  percentiles,
  poolMin,
  poolMax,
}: {
  percentiles: Record<number, number>;
  poolMin: number;
  poolMax: number;
}) {
  const keys = Object.keys(percentiles)
    .map(Number)
    .sort((a, b) => a - b);
  const [hoveredKey, setHoveredKey] = useState<number | null>(null);

  if (keys.length === 0) return null;

  const range = poolMax - poolMin || 1;
  const h = 20;

  return (
    <div className="inline-flex items-end" style={{ height: h, gap: 1 }}>
      {keys.map((k) => {
        const barH = Math.max(
          2,
          ((percentiles[k] - poolMin) / range) * (h - 2),
        );
        return (
          <Tooltip
            key={k}
            placement="top"
            offsetPx={4}
            className="font-mono text-xs whitespace-nowrap"
            render={() => `p${k}: ${percentiles[k].toPrecision(3)}`}
          >
            <span
              className={clsx(
                "inline-block cursor-default rounded-sm bg-[var(--accent)] transition-opacity",
                hoveredKey === null
                  ? "opacity-60"
                  : hoveredKey === k
                    ? "opacity-100"
                    : "opacity-30",
              )}
              onMouseEnter={() => setHoveredKey(k)}
              onMouseLeave={() => setHoveredKey(null)}
              style={{ height: barH, width: 4 }}
            />
          </Tooltip>
        );
      })}
    </div>
  );
}
