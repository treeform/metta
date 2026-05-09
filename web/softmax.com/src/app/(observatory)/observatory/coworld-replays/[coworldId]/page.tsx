import { notFound } from "next/navigation";

import { Card } from "@observatory/components/Card";
import { CoworldReplayFrame } from "@observatory/components/CoworldReplayFrame";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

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
      ) : (
        <CoworldReplayFrame coworldId={coworldId} replayUri={replayUri} />
      )}
    </StandardPageLayout>
  );
}
