"use client";
import clsx from "clsx";
import { FC, useState } from "react";

type CopyableUriProps = {
  uri: string;
  label?: string;
  className?: string;
  width?: "inline" | "full";
};

export const CopyableUri: FC<CopyableUriProps> = ({
  uri,
  label = "Copy",
  className,
  width = "inline",
}) => {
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
        width === "full" ? "w-full max-w-xl" : "inline-flex max-w-full",
        "transition-colors",
        className,
        copied
          ? "border-[var(--accent)] bg-[var(--accent-soft)]"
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
            ? "border-[var(--accent)] text-[var(--accent-strong)]"
            : "border-border-strong text-foreground-muted hover:border-foreground-muted hover:text-foreground",
        )}
      >
        {copied ? "Copied!" : label}
      </button>
    </div>
  );
};
