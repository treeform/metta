"use client";

import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

// TODO: Local type stand-in. Once the v2 backend models are in the OpenAPI
// spec, import from @observatory/lib/api and delete this.
export type DivisionLadderEntryPublic = {
  id: string;
  name: string;
  level: number;
  member_count: number;
};

export type LeagueLadders = Record<string, DivisionLadderEntryPublic[]>;

export function useLeagueLadders(leagueIds: string[]) {
  const key = [...leagueIds].sort().join(",");
  return useAsync<LeagueLadders>(async () => {
    if (leagueIds.length === 0) return {};
    const entries = await Promise.all(
      leagueIds.map(async (id) => {
        const rows = await apiGet<DivisionLadderEntryPublic[]>(
          `/v2/leagues/${id}/division-ladder`,
        );
        return [id, rows] as const;
      }),
    );
    return Object.fromEntries(entries);
  }, [key]);
}
