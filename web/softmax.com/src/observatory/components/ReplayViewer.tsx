"use client";

import { FC, useState } from "react";

import { METTASCOPE_REPLAY_URL_PREFIX } from "../constants";
import { A } from "./A";
import { SmallHeader } from "./SmallHeader";

export function normalizeReplayUrl(
  replayUrl: string | null | undefined,
): string | null {
  if (!replayUrl) return null;
  if (replayUrl.startsWith(METTASCOPE_REPLAY_URL_PREFIX)) {
    return replayUrl;
  }
  return `${METTASCOPE_REPLAY_URL_PREFIX}${replayUrl}`;
}

type ReplayViewerKind = "mettascope" | "bitworld";

type ReplayViewerProps = {
  replayUrl: string | null | undefined;
  label?: string;
  height?: number;
  showExternalLink?: boolean;
  viewer?: ReplayViewerKind;
  downloadUrl?: string | null;
};

export const ReplayViewer: FC<ReplayViewerProps> = ({
  replayUrl,
  label,
  height = 720,
  showExternalLink = true,
  viewer = "mettascope",
  downloadUrl,
}) => {
  const [copied, setCopied] = useState(false);

  const normalized = normalizeReplayUrl(replayUrl);
  const downloadHref = downloadUrl ?? replayUrl ?? null;

  if (!normalized && !downloadHref) {
    return (
      <div className="text-foreground-muted text-sm">No replay available.</div>
    );
  }

  const handleCopyUrl = () => {
    const copyUrl = viewer === "bitworld" ? downloadHref : normalized;
    if (copyUrl) {
      navigator.clipboard.writeText(copyUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  if (viewer === "bitworld") {
    return (
      <div className="space-y-2">
        {label ? <SmallHeader>{label}</SmallHeader> : null}
        {showExternalLink && downloadHref ? (
          <div className="flex items-center gap-3 text-sm">
            <A href={downloadHref} target="_blank" rel="noopener noreferrer">
              Download Replay
            </A>
            <button
              onClick={handleCopyUrl}
              className="text-accent-strong hover:text-accent cursor-pointer hover:underline"
            >
              {copied ? "Copied!" : "Copy Url"}
            </button>
          </div>
        ) : null}
      </div>
    );
  }

  if (!normalized) {
    return (
      <div className="text-foreground-muted text-sm">No replay available.</div>
    );
  }

  return (
    <div className="space-y-2">
      {label ? <SmallHeader>{label}</SmallHeader> : null}
      <div
        className="border-border w-full overflow-hidden rounded border bg-black"
        style={{ height: `min(${height}px, 80vh)`, minHeight: "240px" }}
      >
        <iframe
          src={normalized}
          title={label ?? "Episode replay"}
          className="h-full w-full"
          allowFullScreen
        />
      </div>
      {showExternalLink ? (
        <div className="flex items-center gap-3 text-sm">
          <A href={normalized} target="_blank" rel="noopener noreferrer">
            Open in MettaScope
          </A>
          <button
            onClick={handleCopyUrl}
            className="text-accent-strong hover:text-accent cursor-pointer hover:underline"
          >
            {copied ? "Copied!" : "Copy Url"}
          </button>
        </div>
      ) : null}
    </div>
  );
};
