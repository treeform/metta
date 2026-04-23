"use client";

import clsx from "clsx";
import type { ReactElement, ReactNode } from "react";

import { NavIcon, type NavIconName, PageTitle } from "./components/primitives";
import { DivisionDetail } from "./details/DivisionDetail";
import { EpisodeRequestDetail } from "./details/EpisodeRequestDetail";
import { GameDetail } from "./details/GameDetail";
import { LeagueDetail } from "./details/LeagueDetail";
import { ModDetail } from "./details/ModDetail";
import { PlayerDetail, resolvePlayerName } from "./details/PlayerDetail";
import { PoolDetail } from "./details/PoolDetail";
import { RoundDetail } from "./details/RoundDetail";
import { useExpandableRows } from "./hooks/useExpandableRows";
import { YouTab } from "./YouTab";
import { DivisionMembersList } from "./lists/DivisionMembersList";
import { DivisionsList } from "./lists/DivisionsList";
import { EpisodeRequestsList } from "./lists/EpisodeRequestsList";
import { LeaguesList } from "./lists/LeaguesList";
import { RoundsList } from "./lists/RoundsList";
import { SubmissionsList } from "./lists/SubmissionsList";
import { OverviewPage } from "./OverviewPage";
import { RelationshipMap } from "./RelationshipMap";
import type { DetailView, TabKey, V2ExplorerData } from "./types";
import {
  useV2Explorer,
  V2ExplorerContextValue,
  V2ExplorerProvider,
} from "./V2ExplorerContext";
import { useV2ExplorerData } from "./useV2ExplorerData";
import { useV2ExplorerHashState } from "./useV2ExplorerHashState";
import "./v2.css";

type TabConfig = {
  key: TabKey;
  label: string;
  titleLabel?: string;
  icon?: NavIconName;
  countKey?: keyof V2ExplorerData;
  inNav?: boolean;
  navPosition?: "top" | "bottom";
  component: () => ReactElement;
  subtitle: (data: V2ExplorerData | null) => string;
  ownHeader?: boolean;
};

function RelationshipMapTab() {
  const { data } = useV2Explorer();
  return <RelationshipMap schema={data.schema} />;
}

const TABS: TabConfig[] = [
  {
    key: "you",
    label: "You",
    icon: "you",
    inNav: true,
    navPosition: "top",
    component: YouTab,
    subtitle: () => "Your players, policies, submissions, and activity",
    ownHeader: true,
  },
  {
    key: "overview",
    label: "Overview",
    icon: "overview",
    inNav: true,
    navPosition: "bottom",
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
    key: "relationship-map",
    label: "Relationship Map",
    icon: "map",
    inNav: true,
    navPosition: "bottom",
    component: RelationshipMapTab,
    subtitle: () => "Generated from the live v2 schema",
  },
  {
    key: "submissions",
    label: "Submissions",
    component: SubmissionsList,
    subtitle: (d) => `${d?.submissions.length ?? 0} submissions`,
  },
  {
    key: "league-policy-memberships",
    label: "Division Members",
    component: DivisionMembersList,
    subtitle: (d) =>
      `${d?.leaguePolicyMemberships.length ?? 0} league policy memberships`,
  },
];

const TABS_BY_KEY: Record<TabKey, TabConfig> = TABS.reduce(
  (acc, tab) => ({ ...acc, [tab.key]: tab }),
  {} as Record<TabKey, TabConfig>,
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
    type: "mod",
    tab: "leagues",
    component: (id) => <ModDetail modId={id} />,
    title: (id, d) => d?.mods.find((m) => m.id === id)?.name ?? "Mod",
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
    title: () => "Episode",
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
  const { activeTab, setActiveTab, detailView, setDetailView } =
    useV2ExplorerHashState();
  const { data, loading, refreshing, error, refreshData } = useV2ExplorerData();
  const {
    expandedIds: expandedRoundIds,
    setExpandedIds: setExpandedRoundIds,
    reset: resetExpandedRounds,
  } = useExpandableRows<string>();

  const detail = detailView ? DETAILS_BY_TYPE[detailView.type] : null;
  const activeTabConfig = TABS_BY_KEY[activeTab];
  const effectiveTab = detail ? detail.tab : activeTab;

  function navBadge(countKey: keyof V2ExplorerData | undefined): number | null {
    if (!countKey || !data) return null;
    const value = data[countKey];
    return Array.isArray(value) ? value.length : null;
  }

  function renderMain() {
    if (loading) {
      return (
        <div className="card px-4 py-3 text-sm text-[var(--text-muted)]">
          Loading v2 explorer data...
        </div>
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
      refreshData,
      setActiveTab,
      setDetailView,
      expandedRoundIds,
      setExpandedRoundIds,
    };

    const TabComponent = activeTabConfig.component;
    return (
      <V2ExplorerProvider value={contextValue}>
        {detail ? detail.component(detailView!.id) : <TabComponent />}
      </V2ExplorerProvider>
    );
  }

  function renderPageHeader(): ReactNode {
    if (detail) return null;
    if (activeTabConfig.ownHeader) return null;
    return (
      <PageTitle
        title={activeTabConfig.titleLabel ?? activeTabConfig.label}
        subtitle={activeTabConfig.subtitle(data)}
      />
    );
  }

  function renderNavGroup(position: "top" | "bottom") {
    return TABS.filter((tab) => tab.inNav && tab.navPosition === position).map(
      (tab) => {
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
      },
    );
  }

  return (
    <div className="observatory-v2 flex h-[calc(100dvh-2.75rem-1px)] bg-[var(--bg)] text-[var(--fg)]">
      <aside className="flex w-[208px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)]">
        <div className="px-4 pt-5 pb-3">
          <div className="text-[18px] leading-tight text-[var(--ink)]">
            Observatory
          </div>
        </div>
        <div className="flex flex-1 flex-col gap-[2px] overflow-y-auto px-2 py-1">
          {renderNavGroup("top")}
        </div>
        <div className="mt-auto space-y-2 border-t border-[var(--border)] px-3 pt-4 pb-3">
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
      </aside>

      <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)]">
        <div
          className={clsx(
            activeTabConfig.ownHeader && !detail
              ? ""
              : "mx-auto max-w-[1280px] space-y-6 px-8 py-8",
          )}
        >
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
