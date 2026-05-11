"use client";

import type {
  CompetitionEventPublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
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
};

function buildQuery(params: Record<string, string>): string {
  const sp = new URLSearchParams(params);
  return sp.toString() ? `?${sp.toString()}` : "";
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
      };
    }

    const players = await apiGet<PlayerResponse[]>("/players");
    const playerIds = players.map((p) => p.id);

    const [policyVersions, ...perPlayer] = await Promise.all([
      apiGet<V2PolicyVersionRow[]>("/v2/policy-versions?limit=200&mine=true"),
      ...playerIds.flatMap((pid) => [
        apiGet<LeagueSubmissionPublic[]>(
          `/v2/league-submissions${buildQuery({ player_id: pid })}`,
        ),
        apiGet<LeaguePolicyMembershipPublic[]>(
          `/v2/league-policy-memberships${buildQuery({ player_id: pid })}`,
        ),
        apiGet<CompetitionEventPublic[]>(
          `/v2/competition-events${buildQuery({
            audience: "player",
            player_id: pid,
            limit: "50",
          })}`,
        ),
      ]),
    ]);

    const submissions: LeagueSubmissionPublic[] = [];
    const memberships: LeaguePolicyMembershipPublic[] = [];
    const events: CompetitionEventPublic[] = [];
    for (let i = 0; i < playerIds.length; i++) {
      submissions.push(...(perPlayer[i * 3] as LeagueSubmissionPublic[]));
      memberships.push(
        ...(perPlayer[i * 3 + 1] as LeaguePolicyMembershipPublic[]),
      );
      events.push(...(perPlayer[i * 3 + 2] as CompetitionEventPublic[]));
    }

    return {
      players,
      policyVersions,
      submissions,
      memberships,
      events,
    };
  }, [skip]);
}
