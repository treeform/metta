"use client";

import type {
  CompetitionEventPublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

export type MyOverview = {
  players: PlayerResponse[];
  policyVersions: V2PolicyVersionRow[];
  submissions: LeagueSubmissionPublic[];
  memberships: LeaguePolicyMembershipPublic[];
  events: CompetitionEventPublic[];
  episodeRequests: V2EpisodeRequestRow[];
};

function buildQuery(params: Record<string, string>): string {
  const sp = new URLSearchParams(params);
  return sp.toString() ? `?${sp.toString()}` : "";
}

function uniqueById<T extends { id: string }>(rows: T[]): T[] {
  return Array.from(new Map(rows.map((row) => [row.id, row])).values());
}

export function useMyOverview({ skip = false }: { skip?: boolean } = {}) {
  return useAsync<MyOverview>(async () => {
    if (skip) {
      return {
        players: [],
        policyVersions: [],
        submissions: [],
        memberships: [],
        events: [],
        episodeRequests: [],
      };
    }

    const players = await apiGet<PlayerResponse[]>("/players");
    const playerIds = players.map((p) => p.id);

    const [policyVersions, perPlayer] = await Promise.all([
      apiGet<V2PolicyVersionRow[]>("/v2/policy-versions?limit=200&mine=true"),
      Promise.all(
        playerIds.map(async (pid) => {
          const [submissions, memberships, events, episodeRequests] =
            await Promise.all([
              apiGet<LeagueSubmissionPublic[]>(
                `/v2/league-submissions${buildQuery({
                  player_id: pid,
                  limit: "200",
                })}`,
              ),
              apiGet<LeaguePolicyMembershipPublic[]>(
                `/v2/league-policy-memberships${buildQuery({
                  player_id: pid,
                  limit: "200",
                })}`,
              ),
              apiGet<CompetitionEventPublic[]>(
                `/v2/competition-events${buildQuery({
                  audience: "player",
                  player_id: pid,
                  limit: "50",
                })}`,
              ),
              apiGet<V2EpisodeRequestRow[]>(
                `/v2/episode-requests${buildQuery({
                  player_id: pid,
                  limit: "200",
                })}`,
              ),
            ]);
          return { submissions, memberships, events, episodeRequests };
        }),
      ),
    ]);

    return {
      players,
      policyVersions,
      submissions: perPlayer.flatMap((result) => result.submissions),
      memberships: perPlayer.flatMap((result) => result.memberships),
      events: perPlayer.flatMap((result) => result.events),
      episodeRequests: uniqueById(
        perPlayer.flatMap((result) => result.episodeRequests),
      ),
    };
  }, [skip]);
}
