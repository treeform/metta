"use client";

import { use, useEffect, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { JobsTable } from "@observatory-app/episode-jobs/JobsTable";
import {
  GameStats,
  PoliciesAndAgents,
} from "@observatory-app/episodes/[episodeId]/PoliciesAndAgents";
import { Card } from "@observatory/components/Card";
import { CoworldReplayFrame } from "@observatory/components/CoworldReplayFrame";
import { ReplayViewer } from "@observatory/components/ReplayViewer";
import { SmallHeader } from "@observatory/components/SmallHeader";
import { TagList } from "@observatory/components/TagList";
import { EpisodeWithTags, JobRequest } from "@observatory/lib/repo";

import { BreadcrumbItem } from "../components/Breadcrumbs";
import { DetailHeader } from "../components/DetailHeader";
import { EpisodeCard } from "../components/EpisodeCard";
import type { V2EpisodeRequestRow } from "@observatory/lib/api";

import { apiGet, formatDate, formatOptional, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function EpisodeRequestDetail({ requestId }: { requestId: string }) {
  const { data, setDetailView } = useV2Explorer();
  const { repo, isSoftmaxTeamMember } = use(AppContext);

  const cachedRequest = data.episodeRequests.find((r) => r.id === requestId);
  const [fetchedRequest, setFetchedRequest] =
    useState<V2EpisodeRequestRow | null>(null);

  useEffect(() => {
    if (cachedRequest) return;
    void apiGet<V2EpisodeRequestRow>(`/v2/episode-requests/${requestId}`).then(
      setFetchedRequest,
    );
  }, [requestId, cachedRequest]);

  const request = cachedRequest ?? fetchedRequest;
  const episodeId = request?.episode_id ?? null;
  const jobId = request?.job_id ?? null;

  const [episode, setEpisode] = useState<EpisodeWithTags | null>(null);
  const [episodeLoading, setEpisodeLoading] = useState(false);
  const [jobs, setJobs] = useState<JobRequest[]>([]);

  useEffect(() => {
    if (!episodeId) {
      setEpisode(null);
      setEpisodeLoading(false);
      return;
    }
    let ignore = false;
    setEpisodeLoading(true);
    repo
      .queryEpisodes({ episode_ids: [episodeId], limit: 1, offset: 0 })
      .then((response) => {
        if (ignore) return;
        setEpisode(response.episodes[0] ?? null);
        setEpisodeLoading(false);
      })
      .catch(() => {
        if (ignore) return;
        setEpisodeLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [repo, episodeId]);

  useEffect(() => {
    if (!jobId || !isSoftmaxTeamMember) {
      setJobs([]);
      return;
    }
    let ignore = false;
    repo
      .getJobs({ job_id: jobId, limit: 1 })
      .then((result) => {
        if (ignore) return;
        setJobs(result);
      })
      .catch(() => {
        if (ignore) return;
        setJobs([]);
      });
    return () => {
      ignore = true;
    };
  }, [repo, jobId, isSoftmaxTeamMember]);

  const context = useMemo(() => {
    if (!request) return null;
    const pool = request.pool_id
      ? data.pools.find((p) => p.id === request.pool_id)
      : undefined;
    const round = pool
      ? data.rounds.find((r) => r.id === pool.round_id)
      : undefined;
    const division = round
      ? data.divisions.find((d) => d.id === round.division.id)
      : undefined;
    const league = division
      ? data.leagues.find((l) => l.id === division.league.id)
      : undefined;
    const game = league
      ? data.games.find((g) => g.id === league.game.id)
      : undefined;
    return { pool, round, division, league, game };
  }, [data, request]);

  if (!request) {
    return (
      <div className="text-[var(--fg-muted)]">Episode request not found</div>
    );
  }

  const crumbs: BreadcrumbItem[] = [];
  if (context?.game) {
    crumbs.push({
      label: context.game.name,
      onClick: () => setDetailView({ type: "game", id: context.game!.id }),
    });
  }
  if (context?.league) {
    crumbs.push({
      label: context.league.name,
      onClick: () => setDetailView({ type: "league", id: context.league!.id }),
    });
  }
  if (context?.division) {
    crumbs.push({
      label: context.division.name,
      onClick: () =>
        setDetailView({ type: "division", id: context.division!.id }),
    });
  }
  if (context?.round) {
    crumbs.push({
      label: `Round #${context.round.round_number}`,
      onClick: () => setDetailView({ type: "round", id: context.round!.id }),
    });
  }
  if (context?.pool) {
    crumbs.push({
      label: context.pool.label,
      onClick: () => setDetailView({ type: "pool", id: context.pool!.id }),
    });
  }
  crumbs.push({ label: "Episode" });
  const jobGameEngine = jobs[0]?.job.game_engine as string | undefined;
  const coworldId = request.coworld_id ?? null;
  const isCoworldEpisode = coworldId !== null;
  const replayViewer =
    jobGameEngine === "bitworld" ||
    episode?.tags.game?.startsWith("bitworld_") ||
    request.env_config_name?.startsWith("bitworld_") ||
    request.mod_name === "Among Them"
      ? "bitworld"
      : "mettascope";

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={crumbs}
        title="Episode Request"
        subtitle={
          <>
            <StatusTag status={request.status} />
            <span>
              {request.mod_name ?? request.env_config_name ?? "Coworld"}
            </span>
            <span>seed {formatOptional(request.seed)}</span>
            <span>{formatDate(request.created_at)}</span>
          </>
        }
      />

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5">
        <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">
            Request ID
          </span>
          <span className="font-mono text-[12px]">{request.id}</span>
        </div>
        <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">Mod</span>
          <span>{request.mod_name ?? "None"}</span>
        </div>
        <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">
            Env Config
          </span>
          <span>{request.env_config_name ?? request.env_config_id}</span>
        </div>
        <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">
            Max Steps
          </span>
          <span>{formatOptional(request.max_steps)}</span>
        </div>
        <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">
            Assignments
          </span>
          <span className="font-mono text-[12px]">
            [{request.assignments.join(", ")}]
          </span>
        </div>
        <div className="flex items-baseline gap-3 border-b border-[var(--border)] py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">Job ID</span>
          <span className="font-mono text-[12px]">{request.job_id ?? "—"}</span>
        </div>
        <div className="flex items-baseline gap-3 py-2 text-[13px]">
          <span className="w-36 shrink-0 text-[var(--fg-muted)]">
            Episode ID
          </span>
          {request.episode_id ? (
            <a
              href={`/observatory/episodes/${request.episode_id}`}
              className="font-mono text-[12px] text-[var(--accent-strong)] hover:underline"
            >
              {request.episode_id}
            </a>
          ) : (
            <span className="text-[var(--fg-muted)]">—</span>
          )}
        </div>
      </div>

      <EpisodeCard ep={request} interactive={false} />

      {episodeId &&
        (episode ? (
          coworldId && episode.replay_url ? (
            <div className="space-y-2">
              <CoworldReplayFrame
                coworldId={coworldId}
                replayUri={episode.replay_url}
              />
              {jobId ? (
                <a
                  href={`/api/observatory/jobs/${jobId}/artifacts/replay`}
                  className="text-sm text-[var(--accent-strong)] hover:underline"
                >
                  Download Replay
                </a>
              ) : null}
            </div>
          ) : isCoworldEpisode ? (
            <div className="text-[11px] text-[var(--fg-muted)]">
              No replay available.
            </div>
          ) : (
            <ReplayViewer
              replayUrl={episode.replay_url}
              viewer={replayViewer}
              downloadUrl={
                jobId ? `/api/observatory/jobs/${jobId}/artifacts/replay` : null
              }
            />
          )
        ) : episodeLoading ? (
          <div className="text-[11px] text-[var(--fg-muted)]">
            Loading episode…
          </div>
        ) : null)}

      {episode && <GameStats attributes={episode.attributes} />}

      {isSoftmaxTeamMember && jobId && <PoliciesAndAgents jobId={jobId} />}

      {isSoftmaxTeamMember && jobs.length > 0 && (
        <Card title="Job">
          <JobsTable jobs={jobs} />
        </Card>
      )}

      {episode && (
        <div className="bg-surface border-border rounded-lg border shadow-sm">
          <div className="space-y-6 p-5">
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
        </div>
      )}
    </div>
  );
}
