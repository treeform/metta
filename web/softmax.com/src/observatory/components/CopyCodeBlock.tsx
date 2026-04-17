"use client";

import { useState } from "react";

export function CopyCodeBlock({
  code,
  label,
}: {
  code: string;
  label?: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div>
      {label && (
        <span className="text-foreground-muted mb-1 block text-xs font-medium">
          {label}
        </span>
      )}
      <div className="bg-surface border-border flex items-center gap-2 rounded border px-3 py-2">
        <code className="text-foreground min-w-0 flex-1 overflow-x-auto font-mono text-xs whitespace-nowrap">
          {code}
        </code>
        <button
          type="button"
          onClick={handleCopy}
          className="text-foreground-muted hover:text-foreground shrink-0 cursor-pointer border-0 bg-transparent px-2 py-0.5 text-xs font-medium transition-colors"
          title="Copy to clipboard"
        >
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
    </div>
  );
}
