"use client";

import clsx from "clsx";
import type { ReactElement } from "react";

import { Button } from "@observatory/components/Button";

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
import { GamesList } from "./lists/GamesList";
import { LeaguesList } from "./lists/LeaguesList";
import { ModsList } from "./lists/ModsList";
import { RoundsList } from "./lists/RoundsList";
import { SubmissionsList } from "./lists/SubmissionsList";
import { OwnershipGraph } from "./OwnershipGraph";
import { RelationshipMap } from "./RelationshipMap";
import { V2_SHELL_STYLE } from "./shared";
import type { DetailView, TabKey, V2ExplorerData } from "./types";
import {
  useV2Explorer,
  V2ExplorerContextValue,
  V2ExplorerProvider,
} from "./V2ExplorerContext";
import { useV2ExplorerData } from "./useV2ExplorerData";
import { useV2ExplorerHashState } from "./useV2ExplorerHashState";

const FONT_URL =
  "https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap";

type TabConfig = {
  key: TabKey;
  label: string;
  titleLabel?: string;
  icon?: string;
  countKey?: keyof V2ExplorerData;
  inNav?: boolean;
  navPosition?: "top" | "bottom";
  component: () => ReactElement;
  subtitle: (data: V2ExplorerData | null) => string;
};

function OverviewTab() {
  const { data, setActiveTab, setDetailView } = useV2Explorer();
  return (
    <OwnershipGraph
      data={data}
      onNavigate={(tab, detail) => {
        setActiveTab(tab);
        setDetailView(detail);
      }}
    />
  );
}

function RelationshipMapTab() {
  const { data } = useV2Explorer();
  return <RelationshipMap schema={data.schema} />;
}

const TABS: TabConfig[] = [
  {
    key: "you",
    label: "You",
    icon: "☺",
    inNav: true,
    navPosition: "top",
    component: YouTab,
    subtitle: () => "Your players, policies, submissions, and activity",
  },
  {
    key: "overview",
    label: "Overview",
    icon: "◉",
    inNav: true,
    navPosition: "top",
    component: OverviewTab,
    subtitle: () =>
      "Ownership hierarchy across games, leagues, divisions, and rounds",
  },
  {
    key: "games",
    label: "Games",
    icon: "◆",
    countKey: "games",
    inNav: true,
    navPosition: "top",
    component: GamesList,
    subtitle: (d) => `${d?.games.length ?? 0} active games`,
  },
  {
    key: "mods",
    label: "Mods",
    icon: "⬢",
    countKey: "mods",
    inNav: true,
    navPosition: "top",
    component: ModsList,
    subtitle: (d) => `${d?.mods.length ?? 0} game mods`,
  },
  {
    key: "leagues",
    label: "Leagues",
    icon: "▥",
    countKey: "leagues",
    inNav: true,
    navPosition: "top",
    component: LeaguesList,
    subtitle: (d) => `${d?.leagues.length ?? 0} leagues`,
  },
  {
    key: "divisions",
    label: "Divisions",
    icon: "⇅",
    countKey: "divisions",
    inNav: true,
    navPosition: "top",
    component: DivisionsList,
    subtitle: (d) => `${d?.divisions.length ?? 0} divisions`,
  },
  {
    key: "rounds",
    label: "Rounds",
    icon: "⟳",
    countKey: "rounds",
    inNav: true,
    navPosition: "top",
    component: RoundsList,
    subtitle: (d) => `${d?.rounds.length ?? 0} rounds`,
  },
  {
    key: "episode-requests",
    label: "XP Requests",
    titleLabel: "Experience Requests",
    icon: "✦",
    countKey: "episodeRequests",
    inNav: true,
    navPosition: "top",
    component: EpisodeRequestsList,
    subtitle: (d) =>
      `${d?.episodeRequests.length ?? 0} queued or completed requests`,
  },
  {
    key: "relationship-map",
    label: "Relationship Map",
    icon: "⋈",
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
    tab: "games",
    component: (id) => <GameDetail gameId={id} />,
    title: (id, d) => d?.games.find((g) => g.id === id)?.name ?? "Game",
  },
  {
    type: "mod",
    tab: "mods",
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
    tab: "divisions",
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

  const pageTitle = detail
    ? detail.title(detailView!.id, data)
    : (activeTabConfig.titleLabel ?? activeTabConfig.label);

  const pageSubtitle = detail ? "" : activeTabConfig.subtitle(data);

  function renderMain() {
    if (loading) {
      return (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-sm text-[var(--text-muted)]">
            Loading v2 explorer data...
          </div>
        </div>
      );
    }
    if (!data) {
      return (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-sm text-[var(--text-muted)]">
            The v2 explorer could not load any data.
          </div>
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
              "flex w-full appearance-none items-center gap-2.5 border-0 bg-transparent px-5 py-2.5 text-left text-[12px] font-[var(--font-sans)] font-semibold shadow-none transition-colors duration-100 outline-none",
              active
                ? "border-r-2 border-[var(--accent-strong)] bg-[var(--surface-alt)] text-[var(--foreground)]"
                : "text-[var(--text-muted)] hover:text-[var(--accent)]",
            )}
          >
            <span className="w-5 text-center text-[16px]">{tab.icon}</span>
            <span className="flex-1 text-left">{tab.label}</span>
            {badge !== null ? (
              <span
                className={clsx(
                  "rounded-full px-[7px] py-px text-[10px] font-[var(--font-sans)] font-semibold tabular-nums",
                  active
                    ? "bg-[var(--accent-strong)] text-[var(--cta-foreground)]"
                    : "bg-[var(--surface-alt)] text-[var(--fg-muted)]",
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
    <div
      style={V2_SHELL_STYLE}
      className="flex h-[calc(100dvh-2.75rem-1px)] bg-[var(--bg)] font-[var(--font-sans)] text-[var(--foreground)]"
    >
      <style>{`@import url('${FONT_URL}');`}</style>
      <nav className="flex w-[220px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)]">
        <div className="border-b border-[var(--border)] px-5 pt-5 pb-5">
          <div className="text-[14px] font-[var(--font-sans)] font-semibold tracking-[-0.01em] text-[var(--accent-strong)]">
            Observatory V2
          </div>
        </div>

        <div className="flex-1 overflow-y-auto py-2">
          {renderNavGroup("top")}
        </div>

        <div className="mt-auto border-t border-[var(--border)] pt-3">
          {renderNavGroup("bottom")}
          <div className="px-3 pt-2 pb-3">
            <Button
              onClick={() => void refreshData()}
              disabled={refreshing || loading}
              theme="tertiary"
              size="sm"
              wide
            >
              {refreshing ? "Refreshing..." : "Refresh data"}
            </Button>
          </div>
        </div>
      </nav>

      <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-[30px]">
        {!detail && (
          <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-baseline gap-3">
                <h1 className="text-[22px] leading-[30px] font-[var(--font-sans)] font-bold text-[var(--accent-strong)]">
                  {pageTitle}
                </h1>
                <div className="text-[13px] font-[var(--font-serif)] text-[var(--text-muted)] italic">
                  {pageSubtitle}
                </div>
              </div>
            </div>
          </div>
        )}

        {error ? (
          <div className="mb-4 rounded border border-[rgba(179,110,78,0.35)] bg-[rgba(179,110,78,0.1)] px-3 py-2 text-[13px] font-[var(--font-sans)] text-[var(--breaking)]">
            {error}
          </div>
        ) : null}

        {renderMain()}
      </main>
    </div>
  );
}
