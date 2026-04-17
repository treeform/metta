import clsx from "clsx";
import { FC, useState } from "react";

import { SmallHeader } from "./SmallHeader";

type CommandItemProps = {
  label: string;
  command: string;
  buttonLabel?: string;
};

export const CommandItem: FC<CommandItemProps> = ({
  label,
  command,
  buttonLabel = "Copy",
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
      await navigator.clipboard.writeText(command);
      setCopied(true);
      setTimeout(() => setCopied(false), 1000);
    } catch (error) {
      console.error("Failed to copy to clipboard:", error);
    }
  };

  return (
    <div className="flex flex-col">
      <SmallHeader>{label}</SmallHeader>
      <button
        type="button"
        className={clsx(
          "flex items-center gap-3 rounded-md border px-3 py-2 text-left font-mono",
          "cursor-pointer transition-colors",
          copied
            ? "border-accent bg-accent-soft"
            : "bg-surface-alt border-border hover:border-border-strong",
        )}
        onClick={handleCopy}
      >
        <code className="text-foreground flex-1 text-xs wrap-break-word">
          {command}
        </code>
        <span className="text-accent-strong text-xs font-semibold whitespace-nowrap">
          {copied ? "Copied!" : buttonLabel}
        </span>
      </button>
    </div>
  );
};
