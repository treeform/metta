"use client";

import clsx from "clsx";
import { useState } from "react";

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
  if (keys.length === 0) return null;

  const [hoveredKey, setHoveredKey] = useState<number | null>(null);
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
          <div
            key={k}
            className="relative cursor-default"
            onMouseEnter={() => setHoveredKey(k)}
            onMouseLeave={() => setHoveredKey(null)}
          >
            <div
              className={clsx(
                "rounded-sm bg-[var(--accent)] transition-opacity",
                hoveredKey === null
                  ? "opacity-60"
                  : hoveredKey === k
                    ? "opacity-100"
                    : "opacity-30",
              )}
              style={{ height: barH, width: 4 }}
            />
            {hoveredKey === k && (
              <div
                className="pointer-events-none absolute bottom-full left-1/2 z-50 mb-1 -translate-x-1/2 rounded px-2 py-1 font-mono text-xs whitespace-nowrap text-white shadow-lg"
                style={{ backgroundColor: "rgba(17, 24, 39, 0.97)" }}
              >
                p{k}: {percentiles[k].toPrecision(3)}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
