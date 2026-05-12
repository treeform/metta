"use client";

import clsx from "clsx";
import type { CSSProperties, ReactElement, ReactNode } from "react";
import { use, useEffect, useMemo, useState } from "react";

import type { PlayerResponse } from "@observatory/lib/api";
import {
  adminUsersRoute,
  bardoRoute,
  bedrockUsageRoute,
  chatpropRoute,
  credentialsRoute,
  diagnoseRoute,
  episodeJobsRoute,
  leaderboardRoute,
  myDashboardRoute,
  myPoliciesRoute,
  pantheonRoute,
  policiesRoute,
  profileRoute,
  smartPlugsRoute,
  sqlQueryRoute,
  trainBoardRoute,
  universeRoute,
} from "@observatory/lib/routes";
import { AppContext } from "@observatory-app/AppContext";

import { PlayerSelector } from "./components/PlayerSelector";
import { NavIcon, type NavIconName, PageTitle } from "./components/primitives";
import { DivisionDetail } from "./details/DivisionDetail";
import { CoworldDetail } from "./details/CoworldDetail";
import { EpisodeRequestDetail } from "./details/EpisodeRequestDetail";
import { GameDetail } from "./details/GameDetail";
import { LeagueDetail } from "./details/LeagueDetail";
import { PlayerDetail, resolvePlayerName } from "./details/PlayerDetail";
import { PolicyVersionDetail } from "./details/PolicyVersionDetail";
import { PoolDetail } from "./details/PoolDetail";
import { RoundDetail } from "./details/RoundDetail";
import { useExpandableRows } from "./hooks/useExpandableRows";
import { useMyOverview } from "./hooks/useMyOverview";
import { YouTab } from "./YouTab";
import { DivisionMembersList } from "./lists/DivisionMembersList";
import { DivisionsList } from "./lists/DivisionsList";
import { EpisodeRequestsList } from "./lists/EpisodeRequestsList";
import { LeaguesList } from "./lists/LeaguesList";
import { MyPlayersTab } from "./lists/MyPlayersTab";
import { MyWorldsTab } from "./lists/MyWorldsTab";
import { RoundsList } from "./lists/RoundsList";
import { SubmissionsList } from "./lists/SubmissionsList";
import { UploadsTab } from "./lists/UploadsTab";
import { OverviewPage } from "./OverviewPage";
import { RelationshipMap } from "./RelationshipMap";
import type { DetailView, TabKey, V2ExplorerData } from "./types";
import {
  useV2Explorer,
  V2ExplorerContextValue,
  V2ExplorerProvider,
} from "./V2ExplorerContext";
import {
  EMPTY_EXPLORER_DATA,
  type DataGroup,
  useV2ExplorerData,
} from "./useV2ExplorerData";
import { useV2ExplorerHashState } from "./useV2ExplorerHashState";
import { findGameOfWeekLeague, GAME_OF_WEEK_LABEL } from "./gameOfWeek";
import "./v2.css";

const EMPTY_PLAYERS: PlayerResponse[] = [];
const PUBLIC_DEFAULT_TAB: TabKey = "you";
const SELECTED_PLAYER_STORAGE_KEY = "observatory:v2:selected-player-id";

const COUNT_KEY_GROUPS: Partial<Record<keyof V2ExplorerData, DataGroup>> = {
  leagues: "core",
  divisions: "core",
  submissions: "policies",
  leaguePolicyMemberships: "policies",
  rounds: "rounds",
  episodeRequests: "episodes",
};

const ADMIN_NAV_LINKS = [
  { label: "All Policies", href: policiesRoute() },
  { label: "Episode Jobs", href: episodeJobsRoute() },
  { label: "SQL Query", href: sqlQueryRoute() },
  { label: "Smart Plugs", href: smartPlugsRoute() },
  { label: "Bedrock Usage", href: bedrockUsageRoute() },
];

const ACCOUNT_NAV_LINKS = [
  { label: "User Page", href: myDashboardRoute() },
  { label: "Account Settings", href: "/observatory/account" },
  { label: "Credentials", href: credentialsRoute() },
  { label: "My Policies", href: myPoliciesRoute() },
];

const EXPERIMENTAL_NAV_LINKS = [
  { label: "Bardo", href: bardoRoute() },
  { label: "Chatprop", href: chatpropRoute() },
  { label: "Diagnose", href: diagnoseRoute() },
  { label: "Leaderboard", href: leaderboardRoute() },
  { label: "Pantheon", href: pantheonRoute() },
  { label: "Profile", href: profileRoute() },
  { label: "Train Board", href: trainBoardRoute() },
  { label: "Universe", href: universeRoute() },
];

type TabConfig = {
  key: TabKey;
  label: string;
  titleLabel?: string;
  icon?: NavIconName;
  countKey?: keyof V2ExplorerData;
  inNav?: boolean;
  navPosition?: "top" | "bottom";
  teamOnly?: boolean;
  component: () => ReactElement;
  subtitle: (data: V2ExplorerData | null) => string;
};

function SkeletonBlock({
  className = "",
  style,
}: {
  className?: string;
  style?: CSSProperties;
}): ReactElement {
  const pulse = "animate-pulse rounded bg-[var(--surface-alt)]";
  return <div className={clsx(pulse, className)} style={style} />;
}

function RecentEventsSkeleton() {
  return (
    <div className="mx-auto grid max-w-[1280px] grid-cols-1 gap-10 px-4 pt-0 pb-8 md:grid-cols-[minmax(0,1fr)_340px] md:px-8 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="max-w-[580px] min-w-0">
        <SkeletonBlock className="mb-1 h-9 w-56" />
        <SkeletonBlock className="mb-6 h-4 w-24" />
        <div className="flex flex-col gap-6">
          {Array.from({ length: 2 }).map((_, cardIdx) => (
            <div
              key={cardIdx}
              className="rounded-2xl border border-[var(--border)]"
              style={{ padding: "24px 40px 16px 24px" }}
            >
              <div className="flex items-start gap-3">
                <SkeletonBlock className="h-10 w-10 shrink-0 !rounded-full" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <SkeletonBlock className="h-4 w-32" />
                    <SkeletonBlock className="h-3 w-16" />
                    <SkeletonBlock className="h-3 w-12" />
                  </div>
                  <SkeletonBlock className="mt-1 h-4 w-64" />
                  <SkeletonBlock className="mt-1 h-4 w-40" />
                  <div className="mt-6 flex gap-3 border-b border-[var(--surface-alt)] pb-2">
                    <SkeletonBlock className="h-3 w-6" />
                    <SkeletonBlock className="h-3 w-16" />
                    <SkeletonBlock className="ml-auto h-3 w-12" />
                  </div>
                  {Array.from({ length: cardIdx === 0 ? 6 : 4 }).map((_, i) => (
                    <div key={i} className="flex items-center gap-3 py-2">
                      <SkeletonBlock className="h-4 w-6" />
                      <SkeletonBlock
                        className="h-4"
                        style={{ width: `${160 - i * 12}px` }}
                      />
                      <SkeletonBlock className="ml-auto h-4 w-12" />
                    </div>
                  ))}
                  <div className="mt-4 flex justify-between pt-3">
                    {Array.from({ length: 5 }).map((_, i) => (
                      <SkeletonBlock
                        key={i}
                        className="h-5 w-5 !rounded-full"
                      />
                    ))}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="min-h-[calc(100dvh-2.75rem-1px-4rem)] min-w-0 pl-6">
        <div className="mb-6">
          <SkeletonBlock className="h-4 w-28" />
        </div>
        <div className="flex flex-col gap-6">
          {Array.from({ length: 2 }).map((_, i) => (
            <div
              key={i}
              className="border-l-2 border-[var(--surface-alt)] p-3 pl-4"
            >
              <SkeletonBlock className="mb-2 h-3 w-40" />
              <div className="flex items-baseline justify-between">
                <SkeletonBlock className="h-5 w-24" />
                <SkeletonBlock className="h-6 w-14" />
              </div>
              <SkeletonBlock className="mt-2 h-3 w-32" />
              <SkeletonBlock className="mt-2 h-5 w-16 !rounded-sm" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function PlayerLibrarySkeleton() {
  return (
    <div className="space-y-8">
      <div className="max-w-[820px]">
        <SkeletonBlock className="h-10 w-56" />
        <SkeletonBlock className="mt-2 h-4 w-[420px] max-w-full" />
      </div>
      {Array.from({ length: 2 }).map((_, section) => (
        <section
          key={section}
          className="border-t border-[var(--border-strong)] pt-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex min-w-0 items-start gap-3">
              <SkeletonBlock className="h-12 w-12 !rounded-full" />
              <div>
                <SkeletonBlock className="h-8 w-44" />
                <div className="mt-2 flex gap-3">
                  <SkeletonBlock className="h-3 w-32" />
                  <SkeletonBlock className="h-3 w-24" />
                  <SkeletonBlock className="h-3 w-28" />
                </div>
              </div>
            </div>
            <div className="flex gap-2">
              <SkeletonBlock className="h-8 w-24 !rounded-sm" />
              <SkeletonBlock className="h-8 w-24 !rounded-sm" />
              <SkeletonBlock className="h-8 w-24 !rounded-sm" />
            </div>
          </div>
          <div className="mt-5 min-w-[720px] space-y-3 overflow-hidden">
            <SkeletonBlock className="h-4 w-full" />
            {Array.from({ length: 4 }).map((_, row) => (
              <div
                key={row}
                className="grid grid-cols-[1.4fr_92px_132px_150px_1fr_130px] gap-3 border-b border-[rgba(0,0,0,0.06)] py-3"
              >
                <SkeletonBlock className="h-5 w-40" />
                <SkeletonBlock className="h-5 w-16" />
                <SkeletonBlock className="h-5 w-20" />
                <SkeletonBlock className="h-5 w-28" />
                <SkeletonBlock className="h-5 w-36" />
                <SkeletonBlock className="h-5 w-24" />
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function LeaguePlaySkeleton() {
  return (
    <div className="max-w-[640px] space-y-6">
      <div className="flex flex-wrap gap-2 border-b border-[var(--border)] pb-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <SkeletonBlock key={i} className="h-7 w-28 !rounded-sm" />
        ))}
      </div>
      {Array.from({ length: 3 }).map((_, i) => (
        <div
          key={i}
          className="border-l-2 border-[var(--surface-alt)] py-3 pl-5"
        >
          <SkeletonBlock className="h-7 w-52" />
          <SkeletonBlock className="mt-2 h-4 w-[480px] max-w-full" />
          <div className="mt-5 space-y-3">
            <SkeletonBlock className="h-4 w-40" />
            <SkeletonBlock className="h-4 w-56" />
            <SkeletonBlock className="h-4 w-48" />
          </div>
        </div>
      ))}
    </div>
  );
}

function WorldsSkeleton() {
  return (
    <div className="card max-w-[900px] p-4">
      <SkeletonBlock className="mb-4 h-4 w-28" />
      <div className="space-y-3">
        {Array.from({ length: 5 }).map((_, i) => (
          <div
            key={i}
            className="grid grid-cols-[minmax(0,1fr)_80px_80px_80px_120px] gap-4 border-b border-[var(--border)] pb-3 last:border-0"
          >
            <div>
              <SkeletonBlock className="h-5 w-48" />
              <SkeletonBlock className="mt-2 h-3 w-72 max-w-full" />
            </div>
            <SkeletonBlock className="h-4 w-10" />
            <SkeletonBlock className="h-4 w-10" />
            <SkeletonBlock className="h-4 w-14" />
            <SkeletonBlock className="h-4 w-24" />
          </div>
        ))}
      </div>
    </div>
  );
}

function FreePlaySkeleton() {
  return (
    <div className="space-y-5">
      <SkeletonBlock className="h-10 w-32 !rounded-sm" />
      <div className="grid gap-2 md:grid-cols-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="card p-3">
            <SkeletonBlock className="h-4 w-36" />
            <div className="mt-3 flex gap-3">
              <SkeletonBlock className="h-3 w-14" />
              <SkeletonBlock className="h-3 w-14" />
              <SkeletonBlock className="h-3 w-14" />
            </div>
          </div>
        ))}
      </div>
      <SkeletonBlock className="h-9 w-full" />
      <div className="card p-4">
        <div className="grid grid-cols-[90px_1fr_80px_1.2fr_120px] gap-4 border-b border-[var(--border)] pb-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <SkeletonBlock key={i} className="h-3 w-20" />
          ))}
        </div>
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="grid grid-cols-[90px_1fr_80px_1.2fr_120px] gap-4 border-b border-[var(--border)] py-3 last:border-0"
          >
            <SkeletonBlock className="h-5 w-20" />
            <SkeletonBlock className="h-5 w-32" />
            <SkeletonBlock className="h-5 w-12" />
            <SkeletonBlock className="h-5 w-44" />
            <SkeletonBlock className="h-5 w-24" />
          </div>
        ))}
      </div>
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div className="space-y-6">
      <div>
        <SkeletonBlock className="h-4 w-64" />
        <SkeletonBlock className="mt-8 h-11 w-72" />
        <SkeletonBlock className="mt-2 h-4 w-96 max-w-full" />
      </div>
      <div className="grid gap-3 border-y border-[var(--border)] py-3 md:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i}>
            <SkeletonBlock className="h-3 w-20" />
            <SkeletonBlock className="mt-2 h-5 w-28" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-3">
          <SkeletonBlock className="h-6 w-32" />
          {Array.from({ length: 8 }).map((_, i) => (
            <SkeletonBlock key={i} className="h-8 w-full" />
          ))}
        </div>
        <div className="space-y-3 border-l border-[var(--border)] pl-5">
          <SkeletonBlock className="h-6 w-24" />
          {Array.from({ length: 6 }).map((_, i) => (
            <SkeletonBlock key={i} className="h-12 w-full" />
          ))}
        </div>
      </div>
    </div>
  );
}

function V2LoadingSkeleton({
  tabKey,
  detailType,
}: {
  tabKey: TabKey;
  detailType: DetailView["type"] | null;
}) {
  if (detailType) return <DetailSkeleton />;
  if (tabKey === "you") return <RecentEventsSkeleton />;
  if (tabKey === "my-players") return <PlayerLibrarySkeleton />;
  if (tabKey === "my-worlds") return <WorldsSkeleton />;
  if (tabKey === "leagues") return <LeaguePlaySkeleton />;
  if (tabKey === "episode-requests") return <FreePlaySkeleton />;
  return <WorldsSkeleton />;
}

function RelationshipMapTab() {
  const { data, deferredLoading } = useV2Explorer();
  if (deferredLoading && !data.schema) {
    return <WorldsSkeleton />;
  }
  return <RelationshipMap schema={data.schema} />;
}

const PUBLIC_DEFAULT_TAB_CONFIG: TabConfig = {
  key: PUBLIC_DEFAULT_TAB,
  label: "Recent Events",
  icon: "events",
  inNav: true,
  navPosition: "top",
  component: YouTab,
  subtitle: () => "Latest league outcomes and Observatory activity",
};

const TABS: TabConfig[] = [
  PUBLIC_DEFAULT_TAB_CONFIG,
  {
    key: "leagues",
    label: "League Play",
    titleLabel: "League Play",
    icon: "leagues",
    inNav: true,
    navPosition: "top",
    component: LeaguesList,
    subtitle: () =>
      "Structured competition across games, divisions, standings, and rounds.",
  },
  {
    key: "divisions",
    label: "Divisions",
    icon: "divisions",
    countKey: "divisions",
    inNav: false,
    teamOnly: true,
    component: DivisionsList,
    subtitle: () =>
      "Skill tiers within a league. Policies move between divisions based on performance.",
  },
  {
    key: "rounds",
    label: "Rounds",
    icon: "rounds",
    countKey: "rounds",
    inNav: false,
    teamOnly: true,
    component: RoundsList,
    subtitle: () =>
      "A round is a cohort of episodes run among the policies currently in a division.",
  },
  {
    key: "episode-requests",
    label: "Free Play",
    titleLabel: "Free Play",
    icon: "xp",
    inNav: true,
    navPosition: "top",
    component: EpisodeRequestsList,
    subtitle: () => "Generate experience for policies outside league play.",
  },
  {
    key: "my-players",
    label: "My Players",
    icon: "you",
    inNav: true,
    navPosition: "top",
    component: MyPlayersTab,
    subtitle: () =>
      "Your player library: avatars, champion policies, League Play status, and Free Play experience.",
  },
  {
    key: "my-worlds",
    label: "My Worlds",
    titleLabel: "My Worlds",
    icon: "worlds",
    inNav: true,
    navPosition: "top",
    component: MyWorldsTab,
    subtitle: () => "Coworlds uploaded from the CLI",
  },
  {
    key: "uploads",
    label: "Uploads",
    titleLabel: "Uploads",
    icon: "worlds",
    inNav: false,
    component: UploadsTab,
    subtitle: () => "Images, worlds, and policies uploaded from the CLI",
  },
  {
    key: "overview",
    label: "Overview",
    icon: "overview",
    inNav: true,
    navPosition: "bottom",
    teamOnly: true,
    component: OverviewPage,
    subtitle: () => "How games, leagues, and divisions relate.",
  },
  {
    key: "relationship-map",
    label: "Relationship Map",
    icon: "map",
    inNav: true,
    navPosition: "bottom",
    teamOnly: true,
    component: RelationshipMapTab,
    subtitle: () => "Generated from the live v2 schema",
  },
  {
    key: "submissions",
    label: "My Submissions",
    teamOnly: true,
    component: SubmissionsList,
    subtitle: (d) =>
      `${d?.submissions.length ?? 0} selected-player submissions`,
  },
  {
    key: "league-policy-memberships",
    label: "My Division Members",
    teamOnly: true,
    component: DivisionMembersList,
    subtitle: (d) =>
      `${d?.leaguePolicyMemberships.length ?? 0} selected-player league memberships`,
  },
];

const TABS_BY_KEY: Partial<Record<TabKey, TabConfig>> = TABS.reduce(
  (acc, tab) => ({ ...acc, [tab.key]: tab }),
  {} as Partial<Record<TabKey, TabConfig>>,
);

type DetailConfig = {
  type: DetailView["type"];
  tab: TabKey;
  component: (id: string) => ReactElement;
  title: (id: string, data: V2ExplorerData | null) => string;
};

const DETAILS: DetailConfig[] = [
  {
    type: "game",
    tab: "leagues",
    component: (id) => <GameDetail gameId={id} />,
    title: (id, d) => d?.games.find((g) => g.id === id)?.name ?? "Game",
  },
  {
    type: "league",
    tab: "leagues",
    component: (id) => <LeagueDetail leagueId={id} />,
    title: (id, d) => d?.leagues.find((l) => l.id === id)?.name ?? "League",
  },
  {
    type: "division",
    tab: "leagues",
    component: (id) => <DivisionDetail divisionId={id} />,
    title: (id, d) => d?.divisions.find((x) => x.id === id)?.name ?? "Division",
  },
  {
    type: "round",
    tab: "rounds",
    component: (id) => <RoundDetail roundId={id} />,
    title: (id) => `Round ${id.slice(0, 12)}...`,
  },
  {
    type: "pool",
    tab: "rounds",
    component: (id) => <PoolDetail poolId={id} />,
    title: (id) => `Pool ${id.slice(0, 12)}...`,
  },
  {
    type: "episode-request",
    tab: "episode-requests",
    component: (id) => <EpisodeRequestDetail requestId={id} />,
    title: () => "XP Request",
  },
  {
    type: "coworld",
    tab: "my-worlds",
    component: (id) => <CoworldDetail coworldId={id} />,
    title: () => "World",
  },
  {
    type: "policy-version",
    tab: "my-players",
    component: (id) => <PolicyVersionDetail policyVersionId={id} />,
    title: (id, d) =>
      d?.policyVersions.find((pv) => pv.policy_version_id === id)
        ?.policy_name ?? "Policy",
  },
  {
    type: "player",
    tab: "my-players",
    component: (id) => <PlayerDetail playerId={id} />,
    title: (id, d) => resolvePlayerName(d, id) ?? "Player",
  },
];

const DETAILS_BY_TYPE: Record<DetailView["type"], DetailConfig> =
  DETAILS.reduce(
    (acc, d) => ({ ...acc, [d.type]: d }),
    {} as Record<DetailView["type"], DetailConfig>,
  );

export function V2Explorer() {
  const { isSoftmaxAdmin, isSoftmaxTeamMember } = use(AppContext);
  const {
    activeTab,
    setActiveTab,
    detailView,
    setDetailView,
    gameOfWeekRequested,
    setGameOfWeekRequested,
  } = useV2ExplorerHashState();
  const isPublicCoworldDetail = detailView?.type === "coworld";
  const requestedTabConfig = TABS_BY_KEY[activeTab];
  const requestedTabAllowed =
    !!requestedTabConfig &&
    (isSoftmaxTeamMember || !requestedTabConfig.teamOnly);
  const activeTabConfig =
    requestedTabAllowed && requestedTabConfig
      ? requestedTabConfig
      : PUBLIC_DEFAULT_TAB_CONFIG;
  const detail = detailView ? DETAILS_BY_TYPE[detailView.type] : null;
  const effectiveTab = detail ? detail.tab : activeTabConfig.key;
  const {
    data,
    loading,
    deferredLoading,
    refreshing,
    error,
    refreshData,
    loadedGroups,
    roundsHasMore,
    loadingMoreRounds,
    loadMoreRounds,
  } = useV2ExplorerData({
    activeTab: effectiveTab,
    detailType: detailView?.type ?? null,
    skip: isPublicCoworldDetail,
  });
  const myState = useMyOverview({ skip: isPublicCoworldDetail });
  const {
    expandedIds: expandedRoundIds,
    setExpandedIds: setExpandedRoundIds,
    reset: resetExpandedRounds,
  } = useExpandableRows<string>();
  const [selectedPlayerId, setSelectedPlayerId] = useState<string | null>(() =>
    typeof window === "undefined"
      ? null
      : window.localStorage.getItem(SELECTED_PLAYER_STORAGE_KEY),
  );

  const players = myState.data?.players ?? EMPTY_PLAYERS;
  const preferredPlayerId = useMemo(
    () => (players.find((p) => p.is_default) ?? players[0] ?? null)?.id ?? null,
    [players],
  );
  const selectedPlayer = useMemo(
    () =>
      players.find((p) => p.id === selectedPlayerId) ??
      players.find((p) => p.id === preferredPlayerId) ??
      null,
    [players, preferredPlayerId, selectedPlayerId],
  );
  const gameOfWeekLeague = useMemo(
    () => (data ? findGameOfWeekLeague(data.leagues) : null),
    [data],
  );
  const gameOfWeekActive =
    detailView?.type === "league" && detailView.id === gameOfWeekLeague?.id;

  useEffect(() => {
    if (!myState.data) return;
    if (players.length === 0) {
      setSelectedPlayerId(null);
      return;
    }
    setSelectedPlayerId((current) =>
      current && players.some((player) => player.id === current)
        ? current
        : preferredPlayerId,
    );
  }, [myState.data, players, preferredPlayerId]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (selectedPlayerId) {
      window.localStorage.setItem(
        SELECTED_PLAYER_STORAGE_KEY,
        selectedPlayerId,
      );
    } else {
      window.localStorage.removeItem(SELECTED_PLAYER_STORAGE_KEY);
    }
  }, [selectedPlayerId]);

  useEffect(() => {
    if (requestedTabAllowed) return;
    setActiveTab(PUBLIC_DEFAULT_TAB);
    resetExpandedRounds();
  }, [requestedTabAllowed, resetExpandedRounds, setActiveTab]);

  useEffect(() => {
    if (!gameOfWeekRequested || !data) return;
    setActiveTab("leagues");
    setDetailView(
      gameOfWeekLeague ? { type: "league", id: gameOfWeekLeague.id } : null,
    );
    setGameOfWeekRequested(false);
    resetExpandedRounds();
  }, [
    data,
    gameOfWeekLeague,
    gameOfWeekRequested,
    resetExpandedRounds,
    setActiveTab,
    setDetailView,
    setGameOfWeekRequested,
  ]);

  function navBadge(countKey: keyof V2ExplorerData | undefined): number | null {
    if (!countKey || !data) return null;
    const group = COUNT_KEY_GROUPS[countKey];
    if (group && !loadedGroups.has(group)) return null;
    const value = data[countKey];
    return Array.isArray(value) ? value.length : null;
  }

  function renderMain() {
    if (isPublicCoworldDetail) {
      const contextValue: V2ExplorerContextValue = {
        data: data ?? EMPTY_EXPLORER_DATA,
        deferredLoading,
        myOverview: myState,
        selectedPlayer,
        selectedPlayerId,
        setSelectedPlayerId,
        refreshData,
        setActiveTab,
        setDetailView,
        expandedRoundIds,
        setExpandedRoundIds,
        roundsHasMore,
        loadingMoreRounds,
        loadMoreRounds,
      };
      return (
        <V2ExplorerProvider value={contextValue}>
          <CoworldDetail coworldId={detailView.id} />
        </V2ExplorerProvider>
      );
    }
    if (loading) {
      return (
        <V2LoadingSkeleton
          tabKey={effectiveTab}
          detailType={detailView?.type ?? null}
        />
      );
    }
    if (!data) {
      return (
        <div className="card px-4 py-3 text-sm text-[var(--text-muted)]">
          The v2 explorer could not load any data.
        </div>
      );
    }

    const contextValue: V2ExplorerContextValue = {
      data,
      deferredLoading,
      myOverview: myState,
      selectedPlayer,
      selectedPlayerId,
      setSelectedPlayerId,
      refreshData,
      setActiveTab,
      setDetailView,
      expandedRoundIds,
      setExpandedRoundIds,
      roundsHasMore,
      loadingMoreRounds,
      loadMoreRounds,
    };

    const TabComponent = activeTabConfig.component;
    return (
      <V2ExplorerProvider value={contextValue}>
        {detail ? detail.component(detailView!.id) : <TabComponent />}
      </V2ExplorerProvider>
    );
  }

  function onPlayerCreated(player: PlayerResponse) {
    setSelectedPlayerId(player.id);
    myState.refresh();
    void refreshData();
  }

  function onPlayerUpdated(player: PlayerResponse) {
    if (selectedPlayerId === player.id) {
      setSelectedPlayerId(player.id);
    }
    myState.refresh();
    void refreshData();
  }

  function renderPlayerControl(): ReactNode {
    if (myState.loading) {
      return (
        <span className="text-[12px] text-[var(--fg-muted)] italic">
          Loading player...
        </span>
      );
    }
    if (myState.error) {
      return (
        <span className="text-[12px] text-[var(--err)]">
          Player unavailable
        </span>
      );
    }
    if (players.length === 0) {
      return (
        <span className="text-[12px] text-[var(--fg-muted)] italic">
          No player
        </span>
      );
    }
    return (
      <PlayerSelector
        players={players}
        selectedPlayer={selectedPlayer}
        onSelectPlayer={setSelectedPlayerId}
        onOpenPlayer={(id) => {
          setSelectedPlayerId(id);
          setActiveTab("you");
          setDetailView({ type: "player", id });
          resetExpandedRounds();
        }}
        onPlayerCreated={onPlayerCreated}
        onPlayerUpdated={onPlayerUpdated}
        onDefaultChanged={(player) => {
          setSelectedPlayerId(player.id);
          myState.refresh();
          void refreshData();
        }}
      />
    );
  }

  function renderPageHeader(): ReactNode {
    if (detail) return null;
    if (effectiveTab === "you" || effectiveTab === "my-players") return null;
    return (
      <PageTitle
        title={activeTabConfig.titleLabel ?? activeTabConfig.label}
        subtitle={activeTabConfig.subtitle(data)}
      />
    );
  }

  function renderNavGroup(position: "top" | "bottom") {
    return TABS.filter(
      (tab) =>
        tab.inNav &&
        tab.navPosition === position &&
        (isSoftmaxTeamMember || !tab.teamOnly),
    ).map((tab) => {
      const active = effectiveTab === tab.key;
      const badge = navBadge(tab.countKey);
      return (
        <button
          key={tab.key}
          type="button"
          onClick={() => {
            setActiveTab(tab.key);
            setDetailView(null);
            resetExpandedRounds();
          }}
          className={clsx(
            "navitem flex w-full items-center gap-2.5 rounded-[3px] px-3 py-1.5 text-left text-[12.5px] transition-colors",
            active
              ? "navitem-active font-semibold text-[var(--fg)]"
              : "text-[var(--fg-muted)]",
          )}
        >
          <span
            className={clsx(
              "flex w-4 justify-center",
              active
                ? "text-[var(--accent-strong)]"
                : "text-[var(--fg-subtle)]",
            )}
          >
            {tab.icon ? <NavIcon name={tab.icon} /> : null}
          </span>
          <span className="flex-1">{tab.label}</span>
          {badge !== null ? (
            <span
              className={clsx(
                "inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1.5 text-[10px] font-semibold tabular-nums",
                active
                  ? "bg-[var(--accent-strong)] text-[var(--cta-foreground)]"
                  : "border border-[var(--border)] bg-[var(--surface-alt)] text-[var(--fg-muted)]",
              )}
            >
              {badge}
            </span>
          ) : null}
        </button>
      );
    });
  }

  function openGameOfWeek() {
    setActiveTab("leagues");
    setDetailView(
      gameOfWeekLeague ? { type: "league", id: gameOfWeekLeague.id } : null,
    );
    setGameOfWeekRequested(!gameOfWeekLeague);
    resetExpandedRounds();
  }

  function renderGameOfWeekNavItem() {
    return (
      <button
        type="button"
        onClick={openGameOfWeek}
        className={clsx(
          "navitem flex w-full items-center gap-2.5 rounded-[3px] px-3 py-1.5 text-left text-[12.5px] transition-colors",
          gameOfWeekActive
            ? "navitem-active font-semibold text-[var(--fg)]"
            : "text-[var(--fg-muted)]",
        )}
      >
        <span
          className={clsx(
            "flex w-4 justify-center",
            gameOfWeekActive
              ? "text-[var(--accent-strong)]"
              : "text-[var(--fg-subtle)]",
          )}
        >
          <NavIcon name="leagues" />
        </span>
        <span className="flex-1">{GAME_OF_WEEK_LABEL}</span>
      </button>
    );
  }

  function renderAdminLinks(): ReactNode {
    const links = isSoftmaxAdmin
      ? [...ADMIN_NAV_LINKS, { label: "Users", href: adminUsersRoute() }]
      : ADMIN_NAV_LINKS;

    return (
      <>
        {links.map((link) => (
          <a
            key={link.href}
            href={link.href}
            className="block rounded-[3px] px-3 py-1.5 text-[11.5px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--fg)]"
          >
            {link.label}
          </a>
        ))}
        <details className="group">
          <summary className="cursor-pointer rounded-[3px] px-3 py-1.5 text-[11.5px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--fg)]">
            Experimental
          </summary>
          <div className="mt-1 space-y-0.5 pl-2">
            {EXPERIMENTAL_NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="block rounded-[3px] px-3 py-1.5 text-[11.5px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--fg)]"
              >
                {link.label}
              </a>
            ))}
          </div>
        </details>
      </>
    );
  }

  function renderAccountLinks(): ReactNode {
    return ACCOUNT_NAV_LINKS.map((link) => (
      <a
        key={link.href}
        href={link.href}
        className="block rounded-[3px] px-3 py-1.5 text-[11.5px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--fg)]"
      >
        {link.label}
      </a>
    ));
  }

  function renderMobileNav(): ReactNode {
    const visibleTabs = TABS.filter(
      (tab) =>
        tab.inNav &&
        tab.navPosition === "top" &&
        (isSoftmaxTeamMember || !tab.teamOnly),
    );

    return (
      <div className="sticky top-0 z-20 border-b border-[var(--border)] bg-[var(--surface)] md:hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <a
              href="/observatory/v2"
              className="flex min-w-0 items-center gap-2 no-underline"
            >
              <img
                src="/Assets/Softmax brand mark.svg"
                alt=""
                aria-hidden="true"
                className="h-6 w-auto shrink-0"
              />
              <img
                src="/Assets/softmax_wordmark.png"
                alt="Softmax"
                className="h-4 w-auto shrink-0 dark:[filter:brightness(0)_invert(1)]"
              />
            </a>
          </div>
          {!isPublicCoworldDetail ? (
            <div className="w-[min(48vw,220px)]">{renderPlayerControl()}</div>
          ) : null}
        </div>
        <div className="flex gap-1 overflow-x-auto px-2 pb-2">
          {visibleTabs.map((tab) => {
            const active = effectiveTab === tab.key;
            const badge = navBadge(tab.countKey);
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => {
                  setActiveTab(tab.key);
                  setDetailView(null);
                  resetExpandedRounds();
                }}
                className={clsx(
                  "flex shrink-0 items-center gap-1.5 rounded-[3px] px-2.5 py-1.5 text-[12px]",
                  active
                    ? "bg-[var(--surface-alt)] font-semibold text-[var(--fg)]"
                    : "text-[var(--fg-muted)]",
                )}
              >
                {tab.icon ? <NavIcon name={tab.icon} /> : null}
                <span>{tab.label}</span>
                {badge !== null ? (
                  <span className="text-[10px] text-[var(--fg-subtle)] tabular-nums">
                    {badge}
                  </span>
                ) : null}
              </button>
            );
          })}
          {ACCOUNT_NAV_LINKS.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="flex shrink-0 items-center rounded-[3px] px-2.5 py-1.5 text-[12px] text-[var(--fg-muted)] no-underline"
            >
              {link.label === "Account Settings" ? "Settings" : link.label}
            </a>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="observatory-v2 flex h-[100dvh] bg-[var(--bg)] text-[var(--fg)]">
      <aside className="hidden w-[208px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)] md:flex">
        <div className="border-b border-[var(--border)] px-3 py-3">
          <a
            href="/observatory/v2"
            className="flex min-w-0 items-center gap-2 no-underline"
          >
            <img
              src="/Assets/Softmax brand mark.svg"
              alt=""
              aria-hidden="true"
              className="h-6 w-auto shrink-0"
            />
            <img
              src="/Assets/softmax_wordmark.png"
              alt="Softmax"
              className="h-4 w-auto shrink-0 dark:[filter:brightness(0)_invert(1)]"
            />
          </a>
        </div>
        {!isPublicCoworldDetail ? (
          <div className="border-b border-[var(--border)] px-3 py-2">
            {renderPlayerControl()}
          </div>
        ) : null}
        <div className="flex flex-1 flex-col gap-[2px] overflow-y-auto px-2 py-2">
          {renderGameOfWeekNavItem()}
          {renderNavGroup("top")}
        </div>
        <div className="border-t border-[var(--border)] px-3 pt-3 pb-3">
          <div className="px-3 text-[11px] font-semibold text-[var(--fg-subtle)]">
            Account
          </div>
          <div className="mt-1 space-y-0.5">{renderAccountLinks()}</div>
        </div>
        {isSoftmaxTeamMember ? (
          <div className="max-h-[34dvh] space-y-2 overflow-y-auto border-t border-[var(--border)] px-3 pt-3 pb-3">
            <div className="px-3 text-[11px] font-semibold text-[var(--fg-subtle)]">
              Admin
            </div>
            {renderNavGroup("bottom")}
            {renderAdminLinks()}
            <button
              type="button"
              onClick={() => void refreshData()}
              disabled={refreshing || loading}
              className="w-full rounded-[3px] border border-[var(--border)] py-1.5 text-[11.5px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] disabled:opacity-40"
            >
              {refreshing ? "Refreshing..." : "Refresh data"}
            </button>
          </div>
        ) : null}
      </aside>

      <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)]">
        {renderMobileNav()}
        <div className="mx-auto max-w-[1280px] space-y-6 px-4 py-6 md:px-8 md:py-8">
          {renderPageHeader()}

          {error && !isPublicCoworldDetail ? (
            <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-[13px] text-[var(--err)]">
              {error}
            </div>
          ) : null}

          {renderMain()}
        </div>
      </main>
    </div>
  );
}
