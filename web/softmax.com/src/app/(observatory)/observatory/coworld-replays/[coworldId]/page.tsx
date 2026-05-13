import { notFound } from "next/navigation";

import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";
import { getApiHeadersFromSession } from "@/observatory/auth/server";
import { Card } from "@observatory/components/Card";
import { CoworldReplayFrame } from "@observatory/components/CoworldReplayFrame";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { ReplayViewer } from "@observatory/components/ReplayViewer";
import type { CoworldUploadResponse } from "@observatory/lib/api";

type CoworldGameManifest = {
  game?: {
    name?: unknown;
  };
};

async function getCoworld(coworldId: string): Promise<CoworldUploadResponse> {
  const base = getObservatoryApiBaseUrl().replace(/\/+$/, "");
  const headers = await getApiHeadersFromSession();
  const response = await fetch(
    `${base}/v2/coworlds/${encodeURIComponent(coworldId)}`,
    {
      headers,
      cache: "no-store",
    },
  );
  if (!response.ok) {
    throw new Error(
      `Observatory API ${response.status}: ${await response.text()}`,
    );
  }
  return response.json() as Promise<CoworldUploadResponse>;
}

function coworldGameName(coworld: CoworldUploadResponse): string | null {
  const manifest = coworld.manifest as CoworldGameManifest;
  const gameName = manifest.game?.name;
  return typeof gameName === "string" ? gameName : null;
}

function usesBitWorldReplayViewer(coworld: CoworldUploadResponse): boolean {
  return (
    coworld.name === "among_them" || coworldGameName(coworld) === "among_them"
  );
}

export default async function CoworldReplayPage(
  props: PageProps<"/observatory/coworld-replays/[coworldId]">,
) {
  const { coworldId } = await props.params;
  const searchParams = await props.searchParams;
  const replayUri =
    typeof searchParams?.replay_uri === "string"
      ? searchParams.replay_uri
      : null;

  if (!coworldId) {
    notFound();
  }

  const coworld = replayUri ? await getCoworld(coworldId) : null;
  const useBitWorldViewer = coworld ? usesBitWorldReplayViewer(coworld) : false;

  return (
    <StandardPageLayout>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="text-foreground font-serif text-xl font-semibold">
          Coworld Replay
        </h1>
        <span className="text-foreground-muted font-mono text-xs">
          {coworldId}
        </span>
      </div>

      {!replayUri ? (
        <Card padding="md">
          <div className="text-foreground-muted text-sm">
            Replay not available — missing replay_uri parameter.
          </div>
        </Card>
      ) : useBitWorldViewer ? (
        <ReplayViewer
          replayUrl={replayUri}
          viewer="bitworld"
          height={820}
          downloadUrl={replayUri}
        />
      ) : (
        <CoworldReplayFrame coworldId={coworldId} replayUri={replayUri} />
      )}
    </StandardPageLayout>
  );
}
