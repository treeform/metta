"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type {
  CompetitionEventPublic,
  DivisionPublic,
  GamePublic,
  LeaguePolicyMembershipPublic,
  LeaguePublic,
  LeagueSubmissionPublic,
  PolicyPoolPublic,
  RoundListPublic,
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { clearInFlightGets } from "./inflightRequests";
import { apiGet } from "./shared";
import type { DetailView, TabKey, V2ExplorerData } from "./types";

export type DataGroup =
  | "core"
  | "policies"
  | "events"
  | "rounds"
  | "episodes"
  | "schema";

const GROUP_ORDER: DataGroup[] = [
  "core",
  "policies",
  "events",
  "rounds",
  "episodes",
  "schema",
];

const TAB_GROUPS: Record<TabKey, DataGroup[]> = {
  you: ["core", "rounds"],
  leagues: ["core"],
  uploads: ["core"],
  "my-worlds": ["core"],
  "my-players": ["core", "episodes"],
  overview: ["core", "events"],
  "relationship-map": ["schema"],
  games: ["core"],
  divisions: ["core", "policies", "rounds"],
  "league-policy-memberships": ["core", "policies"],
  submissions: ["core", "policies"],
  rounds: ["core", "rounds"],
  "episode-requests": ["core", "episodes"],
};

const DETAIL_GROUPS: Record<DetailView["type"], DataGroup[]> = {
  game: ["core"],
  league: ["core"],
  division: ["core"],
  round: ["core", "rounds"],
  pool: ["core", "rounds", "episodes"],
  "episode-request": ["core", "rounds", "episodes"],
  coworld: [],
  "policy-version": ["core", "policies", "rounds", "episodes"],
  player: ["core", "policies", "episodes"],
};

export const EMPTY_EXPLORER_DATA: V2ExplorerData = {
  schema: null,
  policyVersions: [],
  games: [],
  leagues: [],
  divisions: [],
  submissions: [],
  leaguePolicyMemberships: [],
  events: [],
  rounds: [],
  pools: [],
  episodeRequests: [],
};

const ROUNDS_FETCH_LIMIT = 200;

type ExplorerDataPatch = Partial<V2ExplorerData> & {
  roundsPage?: {
    nextOffset: number;
    totalCount: number;
  };
};

function groupsFor(
  activeTab: TabKey,
  detailType: DetailView["type"] | null,
): DataGroup[] {
  const groups = new Set<DataGroup>(TAB_GROUPS[activeTab]);
  if (detailType) {
    for (const group of DETAIL_GROUPS[detailType]) {
      groups.add(group);
    }
  }
  return GROUP_ORDER.filter((group) => groups.has(group));
}

async function loadDataGroup(group: DataGroup): Promise<ExplorerDataPatch> {
  switch (group) {
    case "core": {
      const [games, leagues, divisions] = await Promise.all([
        apiGet<GamePublic[]>("/v2/games"),
        apiGet<LeaguePublic[]>("/v2/leagues"),
        apiGet<DivisionPublic[]>("/v2/divisions"),
      ]);
      return { games, leagues, divisions };
    }
    case "policies": {
      const [policyVersions, submissions, leaguePolicyMemberships] =
        await Promise.all([
          apiGet<V2PolicyVersionRow[]>("/v2/policy-versions?limit=200"),
          apiGet<LeagueSubmissionPublic[]>("/v2/league-submissions"),
          apiGet<LeaguePolicyMembershipPublic[]>(
            "/v2/league-policy-memberships",
          ),
        ]);
      return { policyVersions, submissions, leaguePolicyMemberships };
    }
    case "events": {
      const events = await apiGet<CompetitionEventPublic[]>(
        "/v2/competition-events?audience=public&limit=50",
      );
      return { events };
    }
    case "rounds": {
      const rounds = await apiGet<RoundListPublic>(
        `/v2/rounds?limit=${ROUNDS_FETCH_LIMIT}`,
      );
      return {
        rounds: rounds.entries,
        roundsPage: {
          nextOffset: rounds.offset + rounds.entries.length,
          totalCount: rounds.total_count,
        },
      };
    }
    case "episodes": {
      const [pools, episodeRequests] = await Promise.all([
        apiGet<PolicyPoolPublic[]>("/v2/pools?limit=200"),
        apiGet<V2EpisodeRequestRow[]>("/v2/episode-requests?limit=200"),
      ]);
      return { pools, episodeRequests };
    }
    case "schema": {
      const schema = await apiGet<V2ExplorerData["schema"]>(
        "/v2/schema?include_counts=true",
      );
      return { schema };
    }
  }
}

function mergeData(
  base: V2ExplorerData | null,
  patches: ExplorerDataPatch[],
): V2ExplorerData {
  const dataPatches = patches.map(
    ({ roundsPage: _roundsPage, ...patch }) => patch,
  );
  return Object.assign({}, base ?? EMPTY_EXPLORER_DATA, ...dataPatches);
}

export function useV2ExplorerData({
  activeTab,
  detailType,
  skip = false,
}: {
  activeTab: TabKey;
  detailType: DetailView["type"] | null;
  skip?: boolean;
}) {
  const [data, setData] = useState<V2ExplorerData | null>(null);
  const [loading, setLoading] = useState(!skip);
  const [deferredLoading, setDeferredLoading] = useState(!skip);
  const [refreshing, setRefreshing] = useState(false);
  const [loadingMoreRounds, setLoadingMoreRounds] = useState(false);
  const [roundsHasMore, setRoundsHasMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const loadedGroupsRef = useRef<Set<DataGroup>>(new Set());
  const roundsOffset = useRef(0);
  const loadingMoreRoundsRef = useRef(false);
  const requiredGroups = useMemo(
    () => groupsFor(activeTab, detailType),
    [activeTab, detailType],
  );
  const requiredGroupsRef = useRef(requiredGroups);
  requiredGroupsRef.current = requiredGroups;

  const loadGroups = useCallback(
    async (groups: DataGroup[], replace: boolean) => {
      const patches = await Promise.all(groups.map(loadDataGroup));
      for (const patch of patches) {
        if (!patch.roundsPage) continue;
        roundsOffset.current = patch.roundsPage.nextOffset;
        setRoundsHasMore(
          patch.roundsPage.nextOffset < patch.roundsPage.totalCount,
        );
      }
      setData((current) => mergeData(replace ? null : current, patches));
      loadedGroupsRef.current = replace
        ? new Set(groups)
        : new Set([...loadedGroupsRef.current, ...groups]);
    },
    [],
  );

  const loadMoreRounds = useCallback(async (): Promise<
    V2ExplorerData["rounds"]
  > => {
    if (loadingMoreRoundsRef.current || !roundsHasMore) {
      return [];
    }

    loadingMoreRoundsRef.current = true;
    setLoadingMoreRounds(true);
    try {
      const roundsResponse = await apiGet<RoundListPublic>(
        `/v2/rounds?limit=${ROUNDS_FETCH_LIMIT}&offset=${roundsOffset.current}`,
      );
      const nextOffset = roundsResponse.offset + roundsResponse.entries.length;
      const hasMore = nextOffset < roundsResponse.total_count;
      roundsOffset.current = nextOffset;
      setRoundsHasMore(hasMore);
      setData((current) => {
        if (!current) return current;
        return {
          ...current,
          rounds: [...current.rounds, ...roundsResponse.entries],
        };
      });
      return roundsResponse.entries;
    } finally {
      loadingMoreRoundsRef.current = false;
      setLoadingMoreRounds(false);
    }
  }, [roundsHasMore]);

  const refreshData = useCallback(async () => {
    if (skip) return;
    const groups = requiredGroupsRef.current;
    try {
      setRefreshing(true);
      setDeferredLoading(false);
      setError(null);
      clearInFlightGets();
      roundsOffset.current = 0;
      setRoundsHasMore(false);
      await loadGroups(groups, true);
    } catch (loadError) {
      setError(
        loadError instanceof Error ? loadError.message : String(loadError),
      );
    } finally {
      setRefreshing(false);
    }
  }, [loadGroups, skip]);

  useEffect(() => {
    if (skip) {
      setLoading(false);
      setDeferredLoading(false);
      return;
    }

    const missingGroups = requiredGroups.filter(
      (group) => !loadedGroupsRef.current.has(group),
    );
    if (missingGroups.length === 0) {
      setLoading(false);
      setDeferredLoading(false);
      return;
    }

    let cancelled = false;
    async function load() {
      try {
        setLoading(true);
        setDeferredLoading(missingGroups.some((group) => group !== "core"));
        setError(null);
        const patches = await Promise.all(missingGroups.map(loadDataGroup));
        if (cancelled) return;
        for (const patch of patches) {
          if (!patch.roundsPage) continue;
          roundsOffset.current = patch.roundsPage.nextOffset;
          setRoundsHasMore(
            patch.roundsPage.nextOffset < patch.roundsPage.totalCount,
          );
        }
        setData((current) => mergeData(current, patches));
        loadedGroupsRef.current = new Set([
          ...loadedGroupsRef.current,
          ...missingGroups,
        ]);
      } catch (loadError) {
        if (!cancelled) {
          setError(
            loadError instanceof Error ? loadError.message : String(loadError),
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
          setDeferredLoading(false);
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [requiredGroups, skip]);

  return {
    data,
    loading,
    deferredLoading,
    refreshing,
    error,
    setError,
    refreshData,
    loadedGroups: loadedGroupsRef.current,
    roundsHasMore,
    loadingMoreRounds,
    loadMoreRounds,
  };
}
