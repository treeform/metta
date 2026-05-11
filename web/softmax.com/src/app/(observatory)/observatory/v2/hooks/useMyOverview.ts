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

export function useMyOverview({ skip = false }: { skip?: boolean } = {}) {
  return useAsync<MyOverview>(async () => {
    if (skip) {
      return {
        players: [],
        policyVersions: [],
        submissions: [],
        memberships: [],
      };
    }

    const [players, policyVersions, submissions, memberships] =
      await Promise.all([
        apiGet<PlayerResponse[]>("/players"),
        apiGet<V2PolicyVersionRow[]>("/v2/policy-versions?limit=200&mine=true"),
        apiGet<LeagueSubmissionPublic[]>(
          "/v2/league-submissions?mine=true&limit=200",
        ),
        apiGet<LeaguePolicyMembershipPublic[]>(
          "/v2/league-policy-memberships?mine=true&limit=200",
        ),
      ]);

    return {
      players,
      policyVersions,
      submissions,
      memberships,
    };
  }, [skip]);
}
