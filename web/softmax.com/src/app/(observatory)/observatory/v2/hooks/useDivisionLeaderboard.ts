"use client";

import type { LeaderboardEntryPublic } from "@observatory/lib/api";

import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

export function useDivisionLeaderboard(
  divisionId: string | null,
  options: {
    groupBy?: "policy_version" | "player";
    includeRecentRounds?: number;
  } = {},
) {
  const { groupBy, includeRecentRounds } = options;
  return useAsync<LeaderboardEntryPublic[]>(async () => {
    if (!divisionId) return [];
    const params = new URLSearchParams();
    if (groupBy) params.set("group_by", groupBy);
    if (includeRecentRounds != null) {
      params.set("include_recent_rounds", String(includeRecentRounds));
    }
    const qs = params.toString() ? `?${params.toString()}` : "";
    return apiGet<LeaderboardEntryPublic[]>(
      `/v2/divisions/${divisionId}/leaderboard${qs}`,
    );
  }, [divisionId, groupBy, includeRecentRounds]);
}
