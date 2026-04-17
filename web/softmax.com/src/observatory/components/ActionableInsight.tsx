import type { ReactNode } from "react";

import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import type { Insight } from "@observatory/lib/insights";

/** Bold numbers (+31.2, -5, 47%, #2) and policy:version tokens (Softy:v24) */
function formatInsightText(text: string): ReactNode[] {
  return text.split(/(\S+:\S+|[#+-]?\d+\.?\d*%?)/g).map((part, i) =>
    /^(\S+:\S+|[#+-]?\d+\.?\d*%?)$/.test(part) ? (
      <strong key={i} className="text-foreground">
        {part}
      </strong>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

export function ActionableInsight({ insight }: { insight: Insight | null }) {
  if (!insight) return null;

  return (
    <div className="border-ink-terracotta/40 space-y-1.5 border-l-2 pl-3">
      <p className="text-foreground-muted text-[9px] font-semibold tracking-widest uppercase">
        Latest Insight
      </p>
      <p className="text-foreground font-serif text-[15px] leading-snug font-semibold">
        {insight.headline}
      </p>
      <p className="text-foreground-subtle text-xs leading-relaxed">
        {formatInsightText(insight.detail)}{" "}
        <span className="text-foreground">
          {formatInsightText(insight.suggestion)}
        </span>
      </p>
      {insight.codeSnippet && <CopyCodeBlock code={insight.codeSnippet} />}
    </div>
  );
}
