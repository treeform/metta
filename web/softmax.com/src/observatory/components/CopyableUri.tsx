"use client";
import clsx from "clsx";
import { FC, useState } from "react";

type CopyableUriProps = {
  uri: string;
  label?: string;
};

export const CopyableUri: FC<CopyableUriProps> = ({ uri, label = "Copy" }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (
      typeof navigator === "undefined" ||
      typeof navigator.clipboard === "undefined"
    ) {
      return;
    }
    try {
      await navigator.clipboard.writeText(uri);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (error) {
      console.error("Failed to copy to clipboard:", error);
    }
  };

  return (
    <div
      className={clsx(
        "bg-surface flex min-w-0 items-center gap-2 rounded border px-3 py-2 font-mono text-sm",
        "w-full max-w-xl transition-colors",
        copied
          ? "border-blue-500 bg-blue-50 dark:bg-blue-950"
          : "border-border-strong bg-surface-alt hover:border-foreground-muted",
      )}
    >
      <code className="text-foreground min-w-0 flex-1 text-xs break-all select-text">
        {uri}
      </code>
      <button
        type="button"
        onClick={handleCopy}
        className={clsx(
          "shrink-0 rounded border px-2 py-1 text-xs font-semibold whitespace-nowrap transition-colors",
          copied
            ? "border-blue-500 text-blue-600 dark:text-blue-400"
            : "border-border-strong text-foreground-muted hover:border-foreground-muted hover:text-foreground",
        )}
      >
        {copied ? "Copied!" : label}
      </button>
    </div>
  );
};
