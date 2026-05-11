"use client";

import { useCallback, useEffect, useState } from "react";

import type {
  DivisionPublic,
  GamePublic,
  LeaguePolicyMembershipPublic,
  LeaguePublic,
  LeagueSubmissionPublic,
  ModEnvConfigPublic,
  ModPublic,
  CompetitionEventPublic,
  PolicyPoolPublic,
  RoundListPublic,
  V2EnvConfigRow,
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { apiGet } from "./shared";
import type { V2ExplorerData } from "./types";

async function loadExplorerData(): Promise<V2ExplorerData> {
  const [
    schema,
    envConfigs,
    policyVersions,
    games,
    mods,
    modEnvConfigs,
    leagues,
    divisions,
    submissions,
    leaguePolicyMemberships,
    events,
    rounds,
    pools,
    episodeRequests,
  ] = await Promise.all([
    apiGet<V2ExplorerData["schema"]>("/v2/schema?include_counts=true"),
    apiGet<V2EnvConfigRow[]>("/v2/env-configs?limit=200"),
    apiGet<V2PolicyVersionRow[]>("/v2/policy-versions?limit=200"),
    apiGet<GamePublic[]>("/v2/games"),
    apiGet<ModPublic[]>("/v2/mods"),
    apiGet<ModEnvConfigPublic[]>("/v2/mod-env-configs"),
    apiGet<LeaguePublic[]>("/v2/leagues"),
    apiGet<DivisionPublic[]>("/v2/divisions"),
    apiGet<LeagueSubmissionPublic[]>("/v2/league-submissions"),
    apiGet<LeaguePolicyMembershipPublic[]>("/v2/league-policy-memberships"),
    apiGet<CompetitionEventPublic[]>(
      "/v2/competition-events?audience=public&limit=50",
    ),
    apiGet<RoundListPublic>("/v2/rounds?limit=200"),
    apiGet<PolicyPoolPublic[]>("/v2/pools?limit=200"),
    apiGet<V2EpisodeRequestRow[]>("/v2/episode-requests?limit=200"),
  ]);

  return {
    schema,
    envConfigs,
    policyVersions,
    games,
    mods,
    modEnvConfigs,
    leagues,
    divisions,
    submissions,
    leaguePolicyMemberships,
    events,
    rounds: rounds.entries,
    pools,
    episodeRequests,
  };
}

export function useV2ExplorerData({ skip = false }: { skip?: boolean } = {}) {
  const [data, setData] = useState<V2ExplorerData | null>(null);
  const [loading, setLoading] = useState(!skip);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshData = useCallback(async () => {
    if (skip) return;
    try {
      setRefreshing(true);
      setError(null);
      setData(await loadExplorerData());
    } catch (loadError) {
      setError(
        loadError instanceof Error ? loadError.message : String(loadError),
      );
    } finally {
      setRefreshing(false);
    }
  }, [skip]);

  useEffect(() => {
    if (skip) {
      setLoading(false);
      return;
    }

    async function load() {
      try {
        setLoading(true);
        setError(null);
        setData(await loadExplorerData());
      } catch (loadError) {
        setError(
          loadError instanceof Error ? loadError.message : String(loadError),
        );
      } finally {
        setLoading(false);
      }
    }

    void load();
  }, [skip]);

  return {
    data,
    loading,
    refreshing,
    error,
    setError,
    refreshData,
  };
}
