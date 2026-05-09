import Link from "next/link";
import { notFound } from "next/navigation";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { ReplayViewer } from "@observatory/components/ReplayViewer";
import { SmallHeader } from "@observatory/components/SmallHeader";
import { TagList } from "@observatory/components/TagList";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getObservatoryViewer, getRepo } from "@observatory/lib/repo/server";
import { coworldReplayRoute, episodeJobsRoute } from "@observatory/lib/routes";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";

import { JobsTable } from "../../episode-jobs/JobsTable";
import { GameStats, PoliciesAndAgents } from "./PoliciesAndAgents";

export default async function EpisodeDetailPage(
  props: PageProps<"/observatory/episodes/[episodeId]">,
) {
  const repo = await getRepo();
  const { episodeId } = await props.params;
  const [response, userInfo] = await Promise.all([
    repo.queryEpisodes({
      episode_ids: [episodeId],
      limit: 1,
      offset: 0,
    }),
    getObservatoryViewer(),
  ]);
  const episode = response.episodes[0];
  if (!episode) {
    notFound();
  }
  const isSoftmaxTeamMember = userInfo.is_softmax_team_member;

  const jobs =
    isSoftmaxTeamMember && episode.job_id
      ? await repo.getJobs({ job_id: episode.job_id, limit: 1 })
      : [];
  const isBitWorldEpisode =
    jobs[0]?.job.game_engine === "bitworld" ||
    episode.tags.game?.startsWith("bitworld_");
  const isCoworldEpisode =
    jobs[0]?.job_type === "coworld_episode" || Boolean(episode.tags.coworld_id);
  const coworldId = episode.tags.coworld_id ?? null;
  const replayViewer = isBitWorldEpisode ? "bitworld" : "mettascope";
  const replayDownloadUrl = episode.job_id
    ? `/api/observatory/jobs/${episode.job_id}/artifacts/replay`
    : null;

  return (
    <StandardPageLayout>
      <ServerDebugDrain />
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="text-foreground font-serif text-xl font-semibold">
          Episode
        </h1>
        <span className="text-foreground-muted font-mono text-xs">
          {episodeId}
        </span>
        <span
          className="text-foreground-muted text-sm"
          title={formatDate(episode.created_at)}
        >
          {formatRelativeTime(episode.created_at)}
        </span>
        {isSoftmaxTeamMember && episode.job_id && (
          <Link
            href={episodeJobsRoute({ jobId: episode.job_id })}
            className="text-ink-navy text-sm hover:underline"
          >
            Job: {episode.job_id.slice(0, 8)}
          </Link>
        )}
      </div>

      {isCoworldEpisode && coworldId && episode.replay_url ? (
        <div className="space-y-2">
          <Link
            href={coworldReplayRoute(coworldId, episode.replay_url)}
            className="text-ink-navy text-sm hover:underline"
          >
            View Coworld Replay
          </Link>
          {replayDownloadUrl ? (
            <a
              href={replayDownloadUrl}
              className="text-ink-navy ml-3 text-sm hover:underline"
            >
              Download Replay
            </a>
          ) : null}
        </div>
      ) : isCoworldEpisode ? (
        <div className="text-foreground-muted text-sm">
          No replay available.
        </div>
      ) : (
        <ReplayViewer
          replayUrl={episode.replay_url}
          viewer={replayViewer}
          downloadUrl={replayDownloadUrl}
        />
      )}

      <GameStats attributes={episode.attributes} />
      {isSoftmaxTeamMember ? (
        <PoliciesAndAgents jobId={episode.tags?.job_id} />
      ) : null}

      {jobs.length > 0 && (
        <Card title="Job">
          <JobsTable jobs={jobs} />
        </Card>
      )}

      <Card padding="md">
        <div className="space-y-6">
          <div>
            <SmallHeader>Tags</SmallHeader>
            {Object.keys(episode.tags).length === 0 ? (
              <div className="text-foreground-muted text-sm">
                No tags found.
              </div>
            ) : (
              <TagList tags={episode.tags} />
            )}
          </div>

          <div>
            <SmallHeader>Attributes</SmallHeader>
            {Object.keys(episode.attributes || {}).length === 0 ? (
              <div className="text-foreground-muted text-sm">
                No attributes recorded.
              </div>
            ) : (
              <pre className="bg-surface-alt border-border text-foreground overflow-auto rounded border p-3 text-xs">
                {JSON.stringify(episode.attributes, null, 2)}
              </pre>
            )}
          </div>
        </div>
      </Card>
    </StandardPageLayout>
  );
}
