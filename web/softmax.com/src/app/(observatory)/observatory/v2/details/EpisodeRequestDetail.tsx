"use client";

import { use, useEffect, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { JobsTable } from "@observatory-app/episode-jobs/JobsTable";
import {
  GameStats,
  PoliciesAndAgents,
} from "@observatory-app/episodes/[episodeId]/PoliciesAndAgents";
import { Card } from "@observatory/components/Card";
import { ReplayViewer } from "@observatory/components/ReplayViewer";
import { SmallHeader } from "@observatory/components/SmallHeader";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { TagList } from "@observatory/components/TagList";
import { EpisodeWithTags, JobRequest } from "@observatory/lib/repo";

import { BreadcrumbItem } from "../components/Breadcrumbs";
import { DetailHeader } from "../components/DetailHeader";
import { formatDate, formatOptional, ICONS, StatusTag } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function EpisodeRequestDetail({ requestId }: { requestId: string }) {
  const { data, setDetailView } = useV2Explorer();
  const { repo, isSoftmaxTeamMember } = use(AppContext);

  const request = data.episodeRequests.find((r) => r.id === requestId);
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

  const policyLabels = useMemo(() => {
    const map = new Map<string, string>();
    for (const pv of data.policyVersions) {
      map.set(pv.policy_version_id, `${pv.policy_name}:v${pv.version}`);
    }
    return map;
  }, [data.policyVersions]);

  function policyLabel(pvId: string): string {
    return policyLabels.get(pvId) ?? pvId.slice(0, 8);
  }

  if (!request) {
    return (
      <div className="text-[var(--fg-muted)]">Episode request not found</div>
    );
  }

  const scoreByPolicyVersionId = new Map(
    request.scores.map((score) => [score.policy_version_id, score.score]),
  );
  const resultRows = request.policy_version_ids
    .map((pvId, policyIndex) => ({
      policyIndex,
      policyVersionId: pvId,
      score: scoreByPolicyVersionId.get(pvId) ?? null,
      agentSlots: request.assignments.flatMap((assignment, agentIndex) =>
        assignment === policyIndex ? [agentIndex] : [],
      ),
    }))
    .sort((a, b) => {
      if (a.score == null && b.score == null) {
        return a.policyIndex - b.policyIndex;
      }
      if (a.score == null) {
        return 1;
      }
      if (b.score == null) {
        return -1;
      }
      if (b.score !== a.score) {
        return b.score - a.score;
      }
      return a.policyIndex - b.policyIndex;
    });

  const crumbs: BreadcrumbItem[] = [];
  if (context?.game) {
    crumbs.push({
      label: context.game.name,
      icon: ICONS.game,
      onClick: () => setDetailView({ type: "game", id: context.game!.id }),
    });
  }
  if (context?.league) {
    crumbs.push({
      label: context.league.name,
      icon: ICONS.league,
      onClick: () => setDetailView({ type: "league", id: context.league!.id }),
    });
  }
  if (context?.division) {
    crumbs.push({
      label: context.division.name,
      icon: ICONS.division,
      onClick: () =>
        setDetailView({ type: "division", id: context.division!.id }),
    });
  }
  if (context?.round) {
    crumbs.push({
      label: `Round #${context.round.round_number}`,
      icon: ICONS.round,
      onClick: () => setDetailView({ type: "round", id: context.round!.id }),
    });
  }
  if (context?.pool) {
    crumbs.push({
      label: context.pool.label,
      icon: ICONS.pool,
      onClick: () => setDetailView({ type: "pool", id: context.pool!.id }),
    });
  }
  crumbs.push({ label: "Episode", icon: ICONS.episode });

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={crumbs}
        title="Episode Request"
        subtitle={
          <>
            <StatusTag status={request.status} />
            <span>{request.mod_name}</span>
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
          <span>{request.mod_name}</span>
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

      <div>
        <div className="mb-1 text-[11px] font-medium text-[var(--fg-muted)]">
          Results
        </div>
        {resultRows.length > 0 ? (
          <Table>
            <TableHeader>
              <TH>#</TH>
              <TH>Policy</TH>
              <TH>Agents</TH>
              <TH>Score</TH>
            </TableHeader>
            <TableBody>
              {resultRows.map((row, i) => (
                <TR key={row.policyVersionId}>
                  <TD className="font-bold">{i + 1}</TD>
                  <TD>
                    <div>{policyLabel(row.policyVersionId)}</div>
                    <div className="font-mono text-[11px] text-[var(--fg-muted)]">
                      {row.policyVersionId}
                    </div>
                  </TD>
                  <TD className="font-mono text-[11px] text-[var(--fg-muted)]">
                    [{row.agentSlots.join(", ")}]
                  </TD>
                  <TD>{row.score == null ? "—" : row.score.toFixed(4)}</TD>
                </TR>
              ))}
            </TableBody>
          </Table>
        ) : (
          <div className="text-[11px] text-[var(--fg-muted)]">
            No results yet
          </div>
        )}
      </div>

      {episodeId &&
        (episode ? (
          <ReplayViewer replayUrl={episode.replay_url} />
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
