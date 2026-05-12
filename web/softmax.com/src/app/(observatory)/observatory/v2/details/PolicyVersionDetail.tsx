"use client";

import clsx from "clsx";
import { useMemo, useState } from "react";

import type {
  PolicyVersionRow,
  V2EpisodeRequestRow,
} from "@observatory/lib/api";
import { formatRelativeTime } from "@observatory/utils/datetime";

import { DetailHeader } from "../components/DetailHeader";
import { PlayerAvatar } from "../components/PlayerAvatar";
import { Btn, ChampionBadge } from "../components/primitives";
import { apiGet, formatDate, SectionHeader, StatusTag } from "../shared";
import { useAsync } from "../hooks/useAsync";
import { useV2Explorer } from "../V2ExplorerContext";

type PolicyScorePoint = {
  episode: V2EpisodeRequestRow;
  sampleCount: number;
  sourceScore: number;
  value: number;
};

const LIVE_EPISODE_STATUSES = new Set(["pending", "submitted", "running"]);
const LIVE_ROUND_STATUSES = new Set(["claimed", "running"]);

function uniqueById<T extends { id: string }>(rows: T[]): T[] {
  const byId = new Map<string, T>();
  for (const row of rows) {
    byId.set(row.id, row);
  }
  return [...byId.values()];
}

function scoreForPolicy(
  episode: V2EpisodeRequestRow,
  policyVersionId: string,
): number | null {
  const scores = episode.scores
    .filter((score) => score.policy_version_id === policyVersionId)
    .map((score) => score.score)
    .filter(Number.isFinite);
  if (scores.length === 0) return null;
  return scores.reduce((sum, score) => sum + score, 0) / scores.length;
}

function rollingAverage(
  values: number[],
  index: number,
  windowSize = 20,
): { sampleCount: number; value: number } {
  const start = Math.max(0, index - windowSize + 1);
  const window = values.slice(start, index + 1);
  return {
    sampleCount: window.length,
    value: window.reduce((sum, score) => sum + score, 0) / window.length,
  };
}

function episodeContext(episode: V2EpisodeRequestRow): string {
  return episode.mod_name ?? episode.env_config_name ?? "Free Play";
}

function PolicyPulseSparkline({
  isLive,
  points,
  onEpisodeClick,
}: {
  isLive: boolean;
  points: PolicyScorePoint[];
  onEpisodeClick: (id: string) => void;
}) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <div className="text-[12px] text-[var(--fg-muted)] italic">
        No scored XP yet.
      </div>
    );
  }

  const width = 280;
  const height = 70;
  const pad = 5;
  let min = points[0].value;
  let max = points[0].value;
  for (const point of points.slice(1)) {
    min = Math.min(min, point.value);
    max = Math.max(max, point.value);
  }
  const range = max - min || 1;
  const coordinates = points.map((point, index) => {
    const x =
      points.length === 1
        ? width / 2
        : pad + (index / Math.max(points.length - 1, 1)) * (width - pad * 2);
    const y =
      points.length === 1 || max === min
        ? height / 2
        : height - pad - ((point.value - min) / range) * (height - pad * 2);
    return { ...point, x, y };
  });
  const path = coordinates
    .map((point, index) => {
      return `${index === 0 ? "M" : "L"}${point.x.toFixed(1)},${point.y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="relative mt-2 h-16 max-w-[360px]">
      <svg
        width="100%"
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        aria-hidden="true"
        preserveAspectRatio="none"
        className="absolute top-0 left-0"
        onMouseLeave={() => setActiveIndex(null)}
      >
        {coordinates.length > 1 ? (
          <path
            d={path}
            fill="none"
            stroke="var(--accent-strong)"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.8"
            vectorEffect="non-scaling-stroke"
          />
        ) : null}
      </svg>
      {coordinates.map((point, index) => {
        const xPercent = (point.x / width) * 100;
        const active = activeIndex === index;
        const isLatest = index === coordinates.length - 1;
        return (
          <button
            key={point.episode.id}
            type="button"
            aria-label={`${episodeContext(point.episode)} rolling score ${point.value.toFixed(
              2,
            )}; episode score ${point.sourceScore.toFixed(2)}`}
            onMouseEnter={() => setActiveIndex(index)}
            onFocus={() => setActiveIndex(index)}
            onBlur={() => setActiveIndex(null)}
            onClick={() => onEpisodeClick(point.episode.id)}
            className="group absolute flex h-6 w-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full focus-visible:outline-none"
            style={{ left: `${xPercent}%`, top: `${point.y}px` }}
          >
            <span
              className={clsx(
                "pointer-events-none absolute bottom-full z-10 mb-2 hidden min-w-max rounded-[3px] border border-[var(--border)] bg-[var(--surface)] px-2.5 py-2 text-left text-xs text-[var(--fg)] shadow-lg group-hover:block group-focus-visible:block",
                active ? "block" : "",
                xPercent < 12
                  ? "left-0"
                  : xPercent > 88
                    ? "right-0"
                    : "left-1/2 -translate-x-1/2",
              )}
            >
              <span className="block text-base leading-none font-[var(--font-serif)] font-semibold tabular-nums">
                {point.value.toFixed(2)}
              </span>
              <span className="mt-1 block text-[10px] font-semibold tracking-wide text-[var(--fg-muted)] uppercase">
                {episodeContext(point.episode)}
              </span>
              <span className="mt-0.5 block text-[var(--fg-muted)]">
                {point.sampleCount < 20
                  ? `${point.sampleCount} scored sample${
                      point.sampleCount === 1 ? "" : "s"
                    }`
                  : "Last 20 scored"}
                {" · "}
                Episode {point.sourceScore.toFixed(2)}
              </span>
              <span className="mt-0.5 block text-[var(--fg-muted)]">
                {formatRelativeTime(point.episode.created_at)}
              </span>
            </span>
            <span
              className={clsx(
                "block rounded-full border-2 border-[var(--accent-strong)] bg-[var(--surface)] transition-all group-hover:bg-[var(--accent-strong)] group-hover:opacity-100 group-focus-visible:bg-[var(--accent-strong)] group-focus-visible:opacity-100",
                isLatest ? "h-3 w-3 opacity-100" : "h-2.5 w-2.5 opacity-0",
                isLive && isLatest ? "sparkline-live-point" : "",
              )}
            />
          </button>
        );
      })}
    </div>
  );
}

export function PolicyVersionDetail({
  policyVersionId,
}: {
  policyVersionId: string;
}) {
  const { data, myOverview, setActiveTab, setDetailView } = useV2Explorer();
  const preloadedPolicy =
    myOverview.data?.policyVersions.find(
      (row) => row.policy_version_id === policyVersionId,
    ) ??
    data.policyVersions.find(
      (row) => row.policy_version_id === policyVersionId,
    );
  const fetchedPolicy = useAsync(async () => {
    if (preloadedPolicy) return null;
    const row = await apiGet<PolicyVersionRow>(
      `/stats/policy-versions/${encodeURIComponent(policyVersionId)}`,
    );
    return {
      policy_version_id: row.id,
      policy_id: row.policy_id,
      policy_name: row.name,
      version: row.version,
      player_id: null,
      player_name: null,
      created_at: row.created_at,
    };
  }, [policyVersionId, preloadedPolicy]);
  const policy = preloadedPolicy ?? fetchedPolicy.data;
  const policyLoading = !preloadedPolicy && fetchedPolicy.loading;
  const policyError = !preloadedPolicy ? fetchedPolicy.error : null;
  const memberships = uniqueById([
    ...data.leaguePolicyMemberships,
    ...(myOverview.data?.memberships ?? []),
  ]);
  const allSubmissions = uniqueById([
    ...data.submissions,
    ...(myOverview.data?.submissions ?? []),
  ]);
  const allEpisodeRequests = uniqueById([
    ...data.episodeRequests,
    ...(myOverview.data?.episodeRequests ?? []),
  ]);
  const liveMemberships = memberships
    .filter((membership) => membership.policy_version.id === policyVersionId)
    .filter((membership) => membership.is_active);
  const championMemberships = liveMemberships.filter(
    (membership) => membership.is_champion,
  );
  const submissions = allSubmissions.filter(
    (submission) => submission.policy_version.id === policyVersionId,
  );
  const episodes = allEpisodeRequests.filter(
    (episode) =>
      episode.policy_version_ids.includes(policyVersionId) ||
      episode.participants.some(
        (participant) => participant.policy_version_id === policyVersionId,
      ),
  );
  const liveEpisodes = episodes.filter((episode) =>
    LIVE_EPISODE_STATUSES.has(episode.status),
  );
  const liveDivisionIds = new Set(
    liveMemberships.map((membership) => membership.division.id),
  );
  const hasLiveLeagueRound = data.rounds.some(
    (round) =>
      liveDivisionIds.has(round.division.id) &&
      LIVE_ROUND_STATUSES.has(round.status),
  );
  const sparklineLive = liveEpisodes.length > 0 || hasLiveLeagueRound;
  const scoredEpisodes = episodes
    .map((episode) => ({
      episode,
      score: scoreForPolicy(episode, policyVersionId),
    }))
    .filter((row): row is { episode: V2EpisodeRequestRow; score: number } =>
      Number.isFinite(row.score),
    )
    .sort((a, b) => a.episode.created_at.localeCompare(b.episode.created_at));
  const scoreValues = scoredEpisodes.map((row) => row.score);
  const scorePoints = scoredEpisodes.slice(-24).map((row, index) => {
    const absoluteIndex =
      scoredEpisodes.length - Math.min(scoredEpisodes.length, 24) + index;
    const rolling = rollingAverage(scoreValues, absoluteIndex);
    return {
      episode: row.episode,
      sampleCount: rolling.sampleCount,
      sourceScore: row.score,
      value: rolling.value,
    };
  });
  const rollingScores = scoredEpisodes.map((row, index) => ({
    ...row,
    ...rollingAverage(scoreValues, index),
  }));
  const current = rollingScores[rollingScores.length - 1]?.value ?? null;
  const best =
    rollingScores.length > 0
      ? rollingScores.reduce(
          (bestValue, row) => Math.max(bestValue, row.value),
          Number.NEGATIVE_INFINITY,
        )
      : null;
  const average =
    scoredEpisodes.length > 0
      ? scoredEpisodes.reduce((sum, row) => sum + row.score, 0) /
        scoredEpisodes.length
      : null;
  const recentEpisodes = [...episodes]
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, 10);

  const policyLabel = policy
    ? `${policy.policy_name}:v${policy.version}`
    : policyVersionId;
  const playerName = policy?.player_name ?? "Unassigned";
  const title = policy ? policyLabel : "Policy version";
  const media = policy ? (
    <PlayerAvatar name={policy.policy_name} size={64} alt="" />
  ) : null;

  const breadcrumbs = [
    {
      label: "My Players",
      onClick: () => {
        setActiveTab("my-players");
        setDetailView(null);
      },
    },
    ...(policy?.player_id
      ? [
          {
            label: playerName,
            onClick: () => {
              setActiveTab("my-players");
              setDetailView({ type: "player" as const, id: policy.player_id! });
            },
          },
        ]
      : []),
    { label: policyLabel },
  ];

  if (!policy) {
    return (
      <div className="space-y-6">
        <DetailHeader
          breadcrumbs={breadcrumbs}
          title={title}
          media={media}
          subtitle={
            policyLoading
              ? "Loading policy version..."
              : (policyError?.message ?? "Policy version not found.")
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <DetailHeader
        breadcrumbs={breadcrumbs}
        title={title}
        media={media}
        subtitle={
          <>
            <span>Uploaded {formatDate(policy.created_at)}</span>
            <span>Player: {playerName}</span>
            <span className="font-mono not-italic">
              {policy.policy_version_id}
            </span>
          </>
        }
        right={
          <div className="flex flex-wrap justify-end gap-2">
            <Btn
              tone="secondary"
              size="sm"
              onClick={() => {
                setActiveTab("leagues");
                setDetailView(null);
              }}
            >
              League Play
            </Btn>
            <Btn
              tone="secondary"
              size="sm"
              onClick={() => {
                setActiveTab("episode-requests");
                setDetailView(null);
              }}
            >
              Generate XP
            </Btn>
          </div>
        }
      />

      <section>
        <div className="flex flex-wrap items-center gap-2">
          {liveMemberships.length > 0 ? (
            <span className="rounded-[3px] bg-[rgba(110,128,80,0.16)] px-2 py-1 text-[10px] font-bold tracking-[0.08em] text-[var(--ink-sage)] uppercase">
              Active in League Play
            </span>
          ) : null}
          {championMemberships.length > 0 ? <ChampionBadge /> : null}
          <span className="rounded-[3px] bg-[var(--surface-alt)] px-2 py-1 text-[10px] font-bold tracking-[0.08em] text-[var(--fg-muted)] uppercase">
            {playerName}
          </span>
        </div>
      </section>

      <section>
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h2 className="text-[22px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
              Live League Play
            </h2>
            <p className="mt-1 text-[12px] text-[var(--fg-muted)]">
              Where this policy is currently representing a player.
            </p>
          </div>
          <span className="text-[12px] text-[var(--fg-muted)] tabular-nums">
            {liveMemberships.length} active placement
            {liveMemberships.length === 1 ? "" : "s"}
          </span>
        </div>
        {liveMemberships.length === 0 ? (
          <div className="py-4 text-[13px] text-[var(--fg-muted)] italic">
            Not active in League Play right now.
          </div>
        ) : (
          <div className="space-y-2">
            {liveMemberships.map((membership) => (
              <button
                key={membership.id}
                type="button"
                onClick={() => {
                  setActiveTab("leagues");
                  setDetailView({
                    type: "division",
                    id: membership.division.id,
                  });
                }}
                className="group grid w-full gap-3 border-l-2 border-[var(--accent-strong)] bg-[var(--surface-alt)] px-4 py-3 text-left transition-colors hover:bg-[var(--surface)] md:grid-cols-[1.2fr_1fr_1fr_auto]"
              >
                <div>
                  <div className="text-[18px] leading-tight font-[var(--font-serif)] font-semibold text-[var(--ink)]">
                    {membership.league.name}
                  </div>
                  <div className="mt-0.5 text-[12px] text-[var(--fg-muted)]">
                    {membership.league.game.name}
                  </div>
                </div>
                <div>
                  <div className="eyebrow">Division</div>
                  <div className="mt-0.5 font-semibold text-[var(--fg)]">
                    {membership.division.name}
                  </div>
                </div>
                <div>
                  <div className="eyebrow">Player</div>
                  <div className="mt-0.5 font-semibold text-[var(--fg)]">
                    {membership.player?.name ?? playerName}
                  </div>
                </div>
                <div className="flex items-center gap-2 md:justify-end">
                  {membership.is_champion ? <ChampionBadge /> : null}
                  <span className="text-[11px] text-[var(--fg-muted)]">
                    {membership.start_time
                      ? formatRelativeTime(membership.start_time)
                      : "active"}
                  </span>
                </div>
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="grid gap-6 border-y border-[var(--border)] py-5 md:grid-cols-[1fr_1.35fr_1fr]">
        <div>
          <SectionHeader>Performance Pulse</SectionHeader>
          <div className="grid grid-cols-2 gap-x-6 gap-y-4">
            <div>
              <div className="text-[12px] text-[var(--fg-muted)]">
                Current score
              </div>
              <div className="mt-1 text-[28px] font-[var(--font-serif)] text-[var(--ink)] tabular-nums">
                {current != null ? current.toFixed(2) : "—"}
              </div>
            </div>
            <div>
              <div className="text-[12px] text-[var(--fg-muted)]">
                Best score
              </div>
              <div className="mt-1 text-[28px] font-[var(--font-serif)] text-[var(--ink)] tabular-nums">
                {best != null ? best.toFixed(2) : "—"}
              </div>
            </div>
            <div>
              <div className="text-[12px] text-[var(--fg-muted)]">
                All-time avg
              </div>
              <div className="mt-1 text-[22px] font-[var(--font-serif)] text-[var(--ink)] tabular-nums">
                {average != null ? average.toFixed(2) : "—"}
              </div>
            </div>
            <div>
              <div className="text-[12px] text-[var(--fg-muted)]">Live XP</div>
              <div className="mt-1 text-[22px] font-[var(--font-serif)] text-[var(--ink)] tabular-nums">
                {liveEpisodes.length}
              </div>
            </div>
          </div>
        </div>
        <div>
          <div className="mb-2 flex items-baseline justify-between gap-3">
            <SectionHeader>Rolling Score</SectionHeader>
            <span className="text-[12px] text-[var(--fg-muted)]">
              avg of last 20
            </span>
          </div>
          <PolicyPulseSparkline
            isLive={sparklineLive}
            points={scorePoints}
            onEpisodeClick={(id) => {
              setActiveTab("episode-requests");
              setDetailView({ type: "episode-request", id });
            }}
          />
        </div>
        <div>
          <SectionHeader>League Snapshot</SectionHeader>
          {submissions.length === 0 && liveMemberships.length === 0 ? (
            <div className="text-[12px] text-[var(--fg-muted)] italic">
              No League Play history yet.
            </div>
          ) : (
            <div className="space-y-2 text-[12px]">
              {liveMemberships.slice(0, 3).map((membership) => (
                <div
                  key={membership.id}
                  className="grid grid-cols-[1fr_auto] gap-3"
                >
                  <span className="font-semibold text-[var(--fg)]">
                    {membership.league.name}
                  </span>
                  <span className="text-[var(--fg-muted)]">
                    {membership.division.name}
                  </span>
                </div>
              ))}
              {submissions.slice(0, 3).map((submission) => (
                <div
                  key={submission.id}
                  className="grid grid-cols-[1fr_auto] items-center gap-3"
                >
                  <span className="font-semibold text-[var(--fg)]">
                    {submission.league.name}
                  </span>
                  <StatusTag status={submission.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      <section>
        <div className="mb-3">
          <h2 className="text-[22px] leading-tight font-[var(--font-serif)] text-[var(--ink)]">
            Recent Results
          </h2>
          <p className="mt-1 text-[12px] text-[var(--fg-muted)]">
            Free Play and training episodes involving this policy version.
          </p>
        </div>
        {recentEpisodes.length === 0 ? (
          <div className="py-4 text-[13px] text-[var(--fg-muted)] italic">
            No recent results for this policy version.
          </div>
        ) : (
          <div>
            <div className="eyebrow grid grid-cols-[minmax(0,1fr)_100px_90px_120px] gap-4 border-b border-[var(--border)] pb-2 text-[10px]">
              <span>Experience</span>
              <span>Status</span>
              <span>Score</span>
              <span>Time</span>
            </div>
            {recentEpisodes.map((episode) => {
              const score = scoreForPolicy(episode, policyVersionId);
              return (
                <button
                  key={episode.id}
                  type="button"
                  onClick={() => {
                    setActiveTab("episode-requests");
                    setDetailView({ type: "episode-request", id: episode.id });
                  }}
                  className="grid w-full grid-cols-[minmax(0,1fr)_100px_90px_120px] gap-4 border-b border-[rgba(0,0,0,0.06)] py-3 text-left text-[13px] transition-colors hover:bg-[var(--surface-alt)]"
                >
                  <span className="min-w-0">
                    <span className="block truncate font-semibold text-[var(--ink)]">
                      {episodeContext(episode)}
                    </span>
                    <span className="block truncate text-[11px] text-[var(--fg-muted)]">
                      {episode.id}
                    </span>
                  </span>
                  <span>
                    <StatusTag status={episode.status} />
                  </span>
                  <span className="font-semibold text-[var(--ink)] tabular-nums">
                    {score != null ? score.toFixed(2) : "—"}
                  </span>
                  <span className="text-[var(--fg-muted)]">
                    {formatRelativeTime(episode.created_at)}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
