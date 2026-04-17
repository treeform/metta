"use client";

import { useState } from "react";

const SUBMIT_COMMAND =
  'cogames upload --policy "class=your.PolicyClass" --name "$USER.my-policy"';

export function CopySubmitButton() {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(SUBMIT_COMMAND);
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
