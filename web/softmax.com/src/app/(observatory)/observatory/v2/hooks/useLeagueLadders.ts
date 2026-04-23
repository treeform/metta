"use client";

import type { DivisionLadderEntryPublic } from "@observatory/lib/api";

import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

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
