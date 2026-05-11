"use client";

import { FC, useEffect, useState } from "react";

import { Spinner } from "./Spinner";

type CoworldReplayFrameProps = {
  coworldId: string;
  replayUri: string;
};

export const CoworldReplayFrame: FC<CoworldReplayFrameProps> = ({
  coworldId,
  replayUri,
}) => {
  const [viewerUrl, setViewerUrl] = useState<string | null>(null);
  const [iframeLoaded, setIframeLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setViewerUrl(null);
    setIframeLoaded(false);
    setError(null);
    fetch("/api/observatory/v2/coworlds/replays/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ coworld_id: coworldId, replay_uri: replayUri }),
    })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(await response.text());
        }
        return (await response.json()) as { viewer_url: string };
      })
      .then((session) => {
        if (!cancelled) {
          setViewerUrl(session.viewer_url);
        }
      })
      .catch((sessionError) => {
        if (!cancelled) {
          setError(
            sessionError instanceof Error
              ? sessionError.message
              : "Failed to start replay",
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [coworldId, replayUri]);

  if (error) {
    return <div className="text-foreground-muted text-sm">{error}</div>;
  }

  if (!viewerUrl) {
    return (
      <div
        className="border-border bg-surface-alt flex w-full items-center justify-center gap-2 rounded border"
        style={{ height: "min(820px, 82vh)", minHeight: "360px" }}
        role="status"
      >
        <Spinner />
        <span className="text-foreground-muted text-sm">
          Starting replay...
        </span>
      </div>
    );
  }

  return (
    <div
      className="border-border relative w-full overflow-hidden rounded border bg-black"
      style={{ height: "min(820px, 82vh)", minHeight: "360px" }}
    >
      {!iframeLoaded ? (
        <div
          className="bg-surface-alt absolute inset-0 z-10 flex items-center justify-center gap-2"
          role="status"
        >
          <Spinner />
          <span className="text-foreground-muted text-sm">
            Loading replay...
          </span>
        </div>
      ) : null}
      <iframe
        src={viewerUrl}
        title="Coworld replay"
        className="h-full w-full"
        sandbox="allow-scripts allow-same-origin"
        allowFullScreen
        referrerPolicy="no-referrer"
        onLoad={() => setIframeLoaded(true)}
      />
    </div>
  );
};
