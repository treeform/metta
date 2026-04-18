"use client";

import type {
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
};

function buildQuery(params: Record<string, string>): string {
  const sp = new URLSearchParams(params);
  return sp.toString() ? `?${sp.toString()}` : "";
}

export function useMyOverview() {
  return useAsync<MyOverview>(async () => {
    const players = await apiGet<PlayerResponse[]>("/players");
    const playerIds = players.map((p) => p.id);

    const [allPolicyVersions, ...perPlayer] = await Promise.all([
      apiGet<V2PolicyVersionRow[]>("/v2/policy-versions?limit=200"),
      ...playerIds.flatMap((pid) => [
        apiGet<LeagueSubmissionPublic[]>(
          `/v2/league-submissions${buildQuery({ player_id: pid })}`,
        ),
        apiGet<LeaguePolicyMembershipPublic[]>(
          `/v2/league-policy-memberships${buildQuery({ player_id: pid })}`,
        ),
      ]),
    ]);

    const submissions: LeagueSubmissionPublic[] = [];
    const memberships: LeaguePolicyMembershipPublic[] = [];
    for (let i = 0; i < playerIds.length; i++) {
      submissions.push(...(perPlayer[i * 2] as LeagueSubmissionPublic[]));
      memberships.push(
        ...(perPlayer[i * 2 + 1] as LeaguePolicyMembershipPublic[]),
      );
    }

    const mine = new Set<string>(playerIds);
    const policyVersions = allPolicyVersions.filter(
      (pv) => pv.player_id == null || mine.has(pv.player_id),
    );

    return { players, policyVersions, submissions, memberships };
  }, []);
}
