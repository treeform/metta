"use client";

import { useState } from "react";
import { buildSubmitCommand } from "@observatory/utils/buildSubmitCommand";

export function CopySubmitButton({
  seasonName,
  policyName,
}: {
  seasonName?: string;
  policyName?: string;
} = {}) {
  const [copied, setCopied] = useState(false);
  const command = buildSubmitCommand(policyName, seasonName);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(command);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="text-foreground-muted hover:text-foreground cursor-pointer border-0 bg-transparent text-xs font-medium underline decoration-dotted underline-offset-2 transition-colors"
    >
      {copied ? "Copied!" : "Copy submit command"}
    </button>
  );
}
