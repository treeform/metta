"use client";

import { FC, useEffect, useState } from "react";

import { A } from "./A";

type CoworldReplayFrameProps = {
  coworldId: string;
  replayUri: string;
};

export const CoworldReplayFrame: FC<CoworldReplayFrameProps> = ({
  coworldId,
  replayUri,
}) => {
  const [viewerUrl, setViewerUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setViewerUrl(null);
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
      <div className="text-foreground-muted text-sm">Starting replay...</div>
    );
  }

  return (
    <div className="space-y-2">
      <div
        className="border-border w-full overflow-hidden rounded border bg-black"
        style={{ height: "min(820px, 82vh)", minHeight: "360px" }}
      >
        <iframe
          src={viewerUrl}
          title="Coworld replay"
          className="h-full w-full"
          sandbox="allow-scripts allow-same-origin"
          allowFullScreen
          referrerPolicy="no-referrer"
        />
      </div>
      <div className="text-sm">
        <A href={viewerUrl} target="_blank" rel="noopener noreferrer">
          Open container viewer directly
        </A>
      </div>
    </div>
  );
};
