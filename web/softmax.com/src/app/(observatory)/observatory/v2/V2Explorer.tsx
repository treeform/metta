"use client";

import clsx from "clsx";
import type { ReactElement, ReactNode } from "react";
import { use, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";

import type { PlayerResponse } from "@observatory/lib/api";
import { AppContext } from "@observatory-app/AppContext";

import { PlayerSelector } from "./components/PlayerSelector";
import { NavIcon, type NavIconName, PageTitle } from "./components/primitives";
import { DivisionDetail } from "./details/DivisionDetail";
import { CoworldDetail } from "./details/CoworldDetail";
import { EpisodeRequestDetail } from "./details/EpisodeRequestDetail";
import { GameDetail } from "./details/GameDetail";
import { LeagueDetail } from "./details/LeagueDetail";
import { PlayerDetail, resolvePlayerName } from "./details/PlayerDetail";
import { PoolDetail } from "./details/PoolDetail";
import { RoundDetail } from "./details/RoundDetail";
import { useExpandableRows } from "./hooks/useExpandableRows";
import { useMyOverview } from "./hooks/useMyOverview";
import { YouTab } from "./YouTab";
import { DivisionMembersList } from "./lists/DivisionMembersList";
import { DivisionsList } from "./lists/DivisionsList";
import { EpisodeRequestsList } from "./lists/EpisodeRequestsList";
import { LeaguesList } from "./lists/LeaguesList";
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
import { type DataGroup, useV2ExplorerData } from "./useV2ExplorerData";
import { useV2ExplorerHashState } from "./useV2ExplorerHashState";
import { findGameOfWeekLeague, GAME_OF_WEEK_LABEL } from "./gameOfWeek";
import "./v2.css";

const SELECTED_PLAYER_STORAGE_KEY = "observatory:v2:selected-player-id";
const PLAYER_SELECTOR_PORTAL_ID = "observatory-v2-player-selector-slot";
const EMPTY_PLAYERS: PlayerResponse[] = [];
const PUBLIC_DEFAULT_TAB: TabKey = "you";

const COUNT_KEY_GROUPS: Partial<Record<keyof V2ExplorerData, DataGroup>> = {
  leagues: "core",
  divisions: "core",
  submissions: "policies",
  leaguePolicyMemberships: "policies",
  rounds: "rounds",
  episodeRequests: "episodes",
};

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

function LoadingSkeleton() {
  const pulse = "animate-pulse rounded bg-[var(--surface-alt)]";
  return (
    <div className="mx-auto grid max-w-[1280px] grid-cols-1 gap-10 px-4 pt-0 pb-8 md:grid-cols-[minmax(0,1fr)_340px] md:px-8 xl:grid-cols-[minmax(0,1fr)_380px]">
      {/* Left: The Column feed */}
      <div className="max-w-[580px] min-w-0">
        <div className={`${pulse} mb-1 h-9 w-56`} />
        <div className={`${pulse} mb-6 h-4 w-24`} />
        <div className="flex flex-col gap-6">
          {Array.from({ length: 2 }).map((_, cardIdx) => (
            <div
              key={cardIdx}
              className="rounded-2xl border border-[var(--border)]"
              style={{ padding: "24px 40px 16px 24px" }}
            >
              <div className="flex items-start gap-3">
                <div className={`${pulse} h-10 w-10 shrink-0 !rounded-full`} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <div className={`${pulse} h-4 w-32`} />
                    <div className={`${pulse} h-3 w-16`} />
                    <div className={`${pulse} h-3 w-12`} />
                  </div>
                  <div className={`${pulse} mt-1 h-4 w-64`} />
                  <div className={`${pulse} mt-1 h-4 w-40`} />
                  <div className="mt-6 flex gap-3 border-b border-[var(--surface-alt)] pb-2">
                    <div className={`${pulse} h-3 w-6`} />
                    <div className={`${pulse} h-3 w-16`} />
                    <div className={`${pulse} ml-auto h-3 w-12`} />
                  </div>
                  {Array.from({ length: cardIdx === 0 ? 6 : 4 }).map((_, i) => (
                    <div key={i} className="flex items-center gap-3 py-2">
                      <div className={`${pulse} h-4 w-6`} />
                      <div
                        className={`${pulse} h-4`}
                        style={{ width: `${160 - i * 12}px` }}
                      />
                      <div className={`${pulse} ml-auto h-4 w-12`} />
                    </div>
                  ))}
                  <div className="mt-4 flex justify-between pt-3">
                    {Array.from({ length: 5 }).map((_, i) => (
                      <div
                        key={i}
                        className={`${pulse} h-5 w-5 !rounded-full`}
                      />
                    ))}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
      {/* Right: Your Standings */}
      <div className="min-h-[calc(100dvh-2.75rem-1px-4rem)] min-w-0 pl-6">
        <div className="mb-6">
          <div className={`${pulse} h-4 w-28`} />
        </div>
        <div className="flex flex-col gap-6">
          {Array.from({ length: 2 }).map((_, i) => (
            <div
              key={i}
              className="border-l-2 border-[var(--surface-alt)] p-3 pl-4"
            >
              <div className={`${pulse} mb-2 h-3 w-40`} />
              <div className="flex items-baseline justify-between">
                <div className={`${pulse} h-5 w-24`} />
                <div className={`${pulse} h-6 w-14`} />
              </div>
              <div className={`${pulse} mt-2 h-3 w-32`} />
              <div className={`${pulse} mt-2 h-5 w-16 !rounded-sm`} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function RelationshipMapTab() {
  const { data } = useV2Explorer();
  return <RelationshipMap schema={data.schema} />;
}

const PUBLIC_DEFAULT_TAB_CONFIG: TabConfig = {
  key: PUBLIC_DEFAULT_TAB,
  label: "You",
  icon: "you",
  inNav: true,
  navPosition: "top",
  component: YouTab,
  subtitle: () => "Your players, policies, submissions, and activity",
};

const TABS: TabConfig[] = [
  PUBLIC_DEFAULT_TAB_CONFIG,
  {
    key: "overview",
    label: "Overview",
    icon: "overview",
    inNav: true,
    navPosition: "bottom",
    teamOnly: true,
    component: OverviewPage,
    subtitle: () => "How games, mods, leagues, and divisions relate.",
  },
  {
    key: "leagues",
    label: "Leagues",
    icon: "leagues",
    countKey: "leagues",
    inNav: true,
    navPosition: "top",
    component: LeaguesList,
    subtitle: () =>
      "Competitions grouped by game. Each league has divisions and rounds.",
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
    label: "XP Requests",
    titleLabel: "XP Requests",
    icon: "xp",
    countKey: "episodeRequests",
    inNav: true,
    navPosition: "top",
    component: EpisodeRequestsList,
    subtitle: () => "",
  },
  {
    key: "uploads",
    label: "Uploads",
    titleLabel: "Uploads",
    icon: "worlds",
    inNav: true,
    navPosition: "top",
    component: UploadsTab,
    subtitle: () => "Images, coworlds, and policies uploaded from the CLI",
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
    label: "Submissions",
    teamOnly: true,
    component: SubmissionsList,
    subtitle: (d) => `${d?.submissions.length ?? 0} submissions`,
  },
  {
    key: "league-policy-memberships",
    label: "Division Members",
    teamOnly: true,
    component: DivisionMembersList,
    subtitle: (d) =>
      `${d?.leaguePolicyMemberships.length ?? 0} league policy memberships`,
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
    tab: "uploads",
    component: (id) => <CoworldDetail coworldId={id} />,
    title: () => "World",
  },
  {
    type: "player",
    tab: "you",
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
  const { isSoftmaxTeamMember } = use(AppContext);
  const {
    activeTab,
    setActiveTab,
    detailView,
    setDetailView,
    gameOfWeekRequested,
    setGameOfWeekRequested,
  } = useV2ExplorerHashState();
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
  });
  const myState = useMyOverview();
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
  const [playerSelectorPortalTarget, setPlayerSelectorPortalTarget] =
    useState<HTMLElement | null>(null);
  const players = myState.data?.players ?? EMPTY_PLAYERS;
  const selectedPlayer = useMemo(
    () => players.find((p) => p.id === selectedPlayerId) ?? null,
    [players, selectedPlayerId],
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
    if (selectedPlayerId && players.some((p) => p.id === selectedPlayerId)) {
      return;
    }
    const preferred = players.find((p) => p.is_default) ?? players[0];
    setSelectedPlayerId(preferred.id);
  }, [myState.data, players, selectedPlayerId]);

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
    setPlayerSelectorPortalTarget(
      document.getElementById(PLAYER_SELECTOR_PORTAL_ID),
    );
  }, []);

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
    if (loading) {
      return <LoadingSkeleton />;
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
    if (effectiveTab === "you") return null;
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

  return (
    <div className="observatory-v2 flex h-[calc(100dvh-2.75rem-1px)] bg-[var(--bg)] text-[var(--fg)]">
      {playerSelectorPortalTarget
        ? createPortal(
            <div className="observatory-v2">{renderPlayerControl()}</div>,
            playerSelectorPortalTarget,
          )
        : null}
      <aside className="hidden w-[208px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)] md:flex">
        <div className="flex flex-1 flex-col gap-[2px] overflow-y-auto px-2 py-2">
          {renderGameOfWeekNavItem()}
          {renderNavGroup("top")}
        </div>
        {isSoftmaxTeamMember ? (
          <div className="mt-auto space-y-2 border-t border-[var(--border)] px-3 pt-3 pb-3">
            <div className="px-3 text-[11px] font-semibold text-[var(--fg-subtle)]">
              Admin
            </div>
            {renderNavGroup("bottom")}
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
        <div className="mx-auto max-w-[1280px] space-y-6 px-8 py-8">
          {renderPageHeader()}

          {error ? (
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
