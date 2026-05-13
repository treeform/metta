"use client";

import { FC, useState } from "react";

import { METTASCOPE_REPLAY_URL_PREFIX } from "../constants";
import { coworldReplayRoute } from "../lib/routes";
import { A } from "./A";
import { CopyCodeBlock } from "./CopyCodeBlock";
import { SmallHeader } from "./SmallHeader";

const BITWORLD_AMONG_THEM_VIEWER_URL =
  "https://softmax-public.s3.us-east-1.amazonaws.com/bitworld/among_them/1/replay_viewer.html";
const SOFTMAX_PUBLIC_S3_GLOBAL_URL = "https://softmax-public.s3.amazonaws.com/";
const SOFTMAX_PUBLIC_S3_REGIONAL_URL =
  "https://softmax-public.s3.us-east-1.amazonaws.com/";
const SOFTMAX_PUBLIC_S3_URI = "s3://softmax-public/";
const BITWORLD_AMONG_THEM_REPLAY_PATH = "bitworld/among_them/replays/";
const GENERIC_PUBLIC_REPLAY_PATTERN =
  /^(?:s3:\/\/softmax-public\/|https:\/\/softmax-public\.s3(?:\.us-east-1)?\.amazonaws\.com\/)replays\/([^/?#]+)\.json\.z$/;

export function normalizeReplayUrl(
  replayUrl: string | null | undefined,
): string | null {
  if (!replayUrl) return null;
  if (replayUrl.startsWith(METTASCOPE_REPLAY_URL_PREFIX)) {
    return replayUrl;
  }
  return `${METTASCOPE_REPLAY_URL_PREFIX}${replayUrl}`;
}

export function bitWorldReplayViewerUrl(
  replayUrl: string | null | undefined,
): string | null {
  if (!replayUrl) return null;
  if (replayUrl.startsWith(BITWORLD_AMONG_THEM_VIEWER_URL)) {
    return replayUrl;
  }
  const regionalReplayUrl = bitWorldReplayUrl(replayUrl);
  return `${BITWORLD_AMONG_THEM_VIEWER_URL}?replay=${encodeURIComponent(regionalReplayUrl)}`;
}

export function bitWorldReplayUrl(replayUrl: string): string {
  const genericReplayMatch = replayUrl.match(GENERIC_PUBLIC_REPLAY_PATTERN);
  if (genericReplayMatch) {
    return `${SOFTMAX_PUBLIC_S3_REGIONAL_URL}${BITWORLD_AMONG_THEM_REPLAY_PATH}${genericReplayMatch[1]}.rep`;
  }
  return replayUrl
    .replace(SOFTMAX_PUBLIC_S3_URI, SOFTMAX_PUBLIC_S3_REGIONAL_URL)
    .replace(SOFTMAX_PUBLIC_S3_GLOBAL_URL, SOFTMAX_PUBLIC_S3_REGIONAL_URL);
}

type ReplayViewerKind = "mettascope" | "bitworld" | "coworld";

type ReplayViewerProps = {
  replayUrl: string | null | undefined;
  label?: string;
  height?: number;
  showExternalLink?: boolean;
  viewer?: ReplayViewerKind;
  downloadUrl?: string | null;
  coworldId?: string | null;
};

export const ReplayViewer: FC<ReplayViewerProps> = ({
  replayUrl,
  label,
  height = 720,
  showExternalLink = true,
  viewer = "mettascope",
  downloadUrl,
  coworldId,
}) => {
  const [copied, setCopied] = useState(false);

  const normalized = normalizeReplayUrl(replayUrl);
  const bitWorldViewerUrl =
    viewer === "bitworld" ? bitWorldReplayViewerUrl(replayUrl) : null;
  const downloadHref = downloadUrl ?? replayUrl ?? null;
  const coworldViewerPageUrl =
    viewer === "coworld" && coworldId && replayUrl
      ? coworldReplayRoute(coworldId, replayUrl)
      : null;
  const coworldReplayCommand =
    viewer === "coworld" && coworldId && replayUrl
      ? `uv run coworld replay ${coworldId} ${replayUrl}`
      : null;

  if (
    !normalized &&
    !bitWorldViewerUrl &&
    !coworldViewerPageUrl &&
    !downloadHref
  ) {
    return (
      <div className="text-foreground-muted text-sm">No replay available.</div>
    );
  }

  const handleCopyUrl = () => {
    const copyUrl =
      viewer === "bitworld"
        ? (bitWorldViewerUrl ?? downloadHref)
        : viewer === "coworld"
          ? (coworldViewerPageUrl ?? downloadHref)
          : normalized;
    if (copyUrl) {
      navigator.clipboard.writeText(copyUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  if (viewer === "coworld") {
    return (
      <div className="space-y-2">
        {label ? <SmallHeader>{label}</SmallHeader> : null}
        {coworldViewerPageUrl ? (
          <A
            href={coworldViewerPageUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            Open Viewer
          </A>
        ) : (
          <div className="text-foreground-muted text-sm">
            Replay job unavailable.
          </div>
        )}
        {showExternalLink && downloadHref ? (
          <div className="text-sm">
            <A
              href={downloadHref}
              download
              target="_blank"
              rel="noopener noreferrer"
            >
              Download Replay
            </A>
          </div>
        ) : null}
        {coworldReplayCommand ? (
          <CopyCodeBlock code={coworldReplayCommand} />
        ) : null}
      </div>
    );
  }

  if (viewer === "bitworld") {
    return (
      <div className="space-y-2">
        {label ? <SmallHeader>{label}</SmallHeader> : null}
        {bitWorldViewerUrl ? (
          <div
            className="border-border w-full overflow-hidden rounded border bg-black"
            style={{ height: `min(${height}px, 80vh)`, minHeight: "240px" }}
          >
            <iframe
              src={bitWorldViewerUrl}
              title={label ?? "Episode replay"}
              className="h-full w-full"
              allowFullScreen
            />
          </div>
        ) : null}
        {showExternalLink && downloadHref ? (
          <div className="flex items-center gap-3 text-sm">
            {bitWorldViewerUrl ? (
              <A
                href={bitWorldViewerUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Open Viewer
              </A>
            ) : null}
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
