import { notFound } from "next/navigation";

import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";
import { getApiHeadersFromSession } from "@/observatory/auth/server";
import { Card } from "@observatory/components/Card";
import { CoworldReplayFrame } from "@observatory/components/CoworldReplayFrame";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { ReplayViewer } from "@observatory/components/ReplayViewer";

type CoworldManifestResponse = {
  manifest: {
    game?: {
      name?: string;
    };
  };
};

async function getCoworldGameName(coworldId: string): Promise<string | null> {
  const base = getObservatoryApiBaseUrl().replace(/\/+$/, "");
  const headers = await getApiHeadersFromSession();
  const response = await fetch(
    `${base}/v2/coworlds/${encodeURIComponent(coworldId)}`,
    {
      headers,
      cache: "no-store",
    },
  );
  if (response.status === 404) {
    notFound();
  }
  if (!response.ok) {
    throw new Error(
      `Observatory API ${response.status}: ${await response.text()}`,
    );
  }
  const coworld = (await response.json()) as CoworldManifestResponse;
  return coworld.manifest.game?.name ?? null;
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

  const gameName = replayUri ? await getCoworldGameName(coworldId) : null;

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
      ) : gameName === "among_them" ? (
        <ReplayViewer replayUrl={replayUri} viewer="bitworld" />
      ) : (
        <CoworldReplayFrame coworldId={coworldId} replayUri={replayUri} />
      )}
    </StandardPageLayout>
  );
}
