"use client";

import { useMemo } from "react";

import type { LeaderboardEntryPublic } from "@observatory/lib/api";

import type { V2ExplorerData } from "../types";
import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

export type LeagueEventKind = "crowned" | "climber" | "surge" | "graduated";

export type LeagueEventResponse = {
  id: string;
  kind: LeagueEventKind;
  headline: string;
  body: string;
  policy_name: string;
  policy_version: number;
  player_name: string | null;
  player_id: string | null;
  rank: number | null;
  prev_rank: number | null;
  delta: number;
  division: { id: string; name: string };
  comment_count: number;
  created_at: string;
};

export type Highlight = {
  id: string;
  kind: LeagueEventKind | "round_completed";
  playerId: string | null;
  playerName: string;
  policyLabel: string;
  divisionName: string;
  divisionId: string;
  rank: number;
  totalPolicies: number;
  delta: number;
  avgScore: number | null;
  roundsPlayed: number | null;
  commentCount: number;
  date: string;
};

function serverEventToHighlight(e: LeagueEventResponse): Highlight {
  return {
    id: e.id,
    kind: e.kind,
    playerId: e.player_id,
    playerName: e.player_name ?? e.policy_name,
    policyLabel: `${e.policy_name}:v${e.policy_version}`,
    divisionName: e.division.name,
    divisionId: e.division.id,
    rank: e.rank ?? 0,
    totalPolicies: 0,
    delta: e.delta,
    avgScore: null,
    roundsPlayed: null,
    commentCount: e.comment_count,
    date: e.created_at,
  };
}

function computeHighlightsFromLeaderboards(
  data: V2ExplorerData,
  leaderboards: Record<string, LeaderboardEntryPublic[]>,
): Highlight[] {
  const highlights: Highlight[] = [];

  for (const division of data.divisions) {
    const lb = leaderboards[division.id];

    const completedRounds = data.rounds
      .filter((r) => r.division.id === division.id && r.status === "completed")
      .sort((a, b) => b.round_number - a.round_number);
    const latestRound = completedRounds[0];
    const date =
      latestRound?.completed_at ??
      latestRound?.created_at ??
      new Date().toISOString();

    if (latestRound && completedRounds.length >= 1) {
      highlights.push({
        id: `round-${division.id}-${latestRound.id}`,
        kind: "round_completed",
        playerId: null,
        playerName: "",
        policyLabel: "",
        divisionName: division.name,
        divisionId: division.id,
        rank: latestRound.round_number,
        totalPolicies: lb?.length ?? 0,
        delta: completedRounds.length,
        avgScore: null,
        roundsPlayed: null,
        commentCount: 0,
        date,
      });
    }

    if (!lb || lb.length < 2) continue;

    for (let i = 0; i < lb.length; i++) {
      const entry = lb[i];
      const currentRank = i + 1;
      const playerId = entry.player_id ?? null;
      const playerName = entry.player_name ?? "Unknown";
      const policyLabel = entry.policy_label ?? "unknown";
      const avgScore = entry.avg_score;
      const roundsPlayed = entry.rounds_played;

      if (currentRank === 1) {
        highlights.push({
          id: `crowned-${division.id}-${entry.policy_version_id}`,
          kind: "crowned",
          playerId,
          playerName,
          policyLabel,
          divisionName: division.name,
          divisionId: division.id,
          rank: 1,
          totalPolicies: lb.length,
          delta: 0,
          avgScore,
          roundsPlayed,
          commentCount: 0,
          date,
        });
      }

      if (
        entry.best_rank != null &&
        entry.best_rank < currentRank &&
        currentRank - entry.best_rank >= 3
      ) {
        highlights.push({
          id: `climber-${division.id}-${entry.policy_version_id}`,
          kind: "climber",
          playerId,
          playerName,
          policyLabel,
          divisionName: division.name,
          divisionId: division.id,
          rank: currentRank,
          totalPolicies: lb.length,
          delta: currentRank - entry.best_rank,
          avgScore,
          roundsPlayed,
          commentCount: 0,
          date,
        });
      }

      if (
        entry.rounds_played <= 3 &&
        entry.rounds_played >= 1 &&
        currentRank <= Math.ceil(lb.length / 2) &&
        currentRank > 1
      ) {
        highlights.push({
          id: `surge-${division.id}-${entry.policy_version_id}`,
          kind: "surge",
          playerId,
          playerName,
          policyLabel,
          divisionName: division.name,
          divisionId: division.id,
          rank: currentRank,
          totalPolicies: lb.length,
          delta: lb.length - currentRank,
          avgScore,
          roundsPlayed,
          commentCount: 0,
          date,
        });
      }
    }
  }

  highlights.sort(
    (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime(),
  );
  return highlights;
}

export function useNewsFeed(data: V2ExplorerData) {
  // TODO: /v2/league-events endpoint does not exist yet. This call 404s and
  // falls back to [] on every page load. Remove the call (or gate behind a
  // feature flag) until the backend ships this endpoint.
  const serverEvents = useAsync<LeagueEventResponse[]>(
    () => apiGet<LeagueEventResponse[]>("/v2/league-events").catch(() => []),
    [],
  );

  const divisionIds = useMemo(
    () => data.divisions.map((d) => d.id),
    [data.divisions],
  );
  const key = divisionIds.join(",");

  const leaderboards = useAsync<
    Record<string, LeaderboardEntryPublic[]>
  >(async () => {
    if (divisionIds.length === 0) return {};
    const results = await Promise.all(
      divisionIds.map((id) =>
        apiGet<LeaderboardEntryPublic[]>(
          `/v2/divisions/${id}/leaderboard`,
        ).then((entries) => [id, entries] as const),
      ),
    );
    const map: Record<string, LeaderboardEntryPublic[]> = {};
    for (const [id, entries] of results) map[id] = entries;
    return map;
  }, [key]);

  const highlights = useMemo(() => {
    const server = (serverEvents.data ?? []).map(serverEventToHighlight);

    const clientSide = leaderboards.data
      ? computeHighlightsFromLeaderboards(data, leaderboards.data)
      : [];

    if (server.length > 0) {
      const serverIds = new Set(server.map((h) => h.id));
      const merged = [...server];
      for (const h of clientSide) {
        if (!serverIds.has(h.id)) merged.push(h);
      }
      merged.sort(
        (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime(),
      );
      return merged;
    }

    return clientSide;
  }, [data, serverEvents.data, leaderboards.data]);

  return {
    highlights,
    leaderboards: leaderboards.data ?? {},
    loading: serverEvents.loading && leaderboards.loading,
  };
}
