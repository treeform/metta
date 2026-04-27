// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PlayerResponse } from "@observatory/lib/api";

import { type MyOverviewState, V2ExplorerProvider } from "./V2ExplorerContext";
import type { V2ExplorerData } from "./types";
import { YouTab } from "./YouTab";
import { useLeagueLadders } from "./hooks/useLeagueLadders";

vi.mock("./hooks/useLeagueLadders", () => ({
  useLeagueLadders: vi.fn(),
}));

function buildContext({
  selectedPlayer,
  myOverview,
  data,
}: {
  selectedPlayer: PlayerResponse;
  myOverview: MyOverviewState;
  data: V2ExplorerData;
}) {
  return {
    data,
    myOverview,
    selectedPlayer,
    selectedPlayerId: selectedPlayer.id,
    setSelectedPlayerId: vi.fn(),
    refreshData: vi.fn(async () => {}),
    setActiveTab: vi.fn(),
    setDetailView: vi.fn(),
    expandedRoundIds: new Set<string>(),
    setExpandedRoundIds: vi.fn(),
  };
}

describe("YouTab", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("renders The Moment heading and player name", async () => {
    const selectedPlayer = {
      id: "player_ada",
      name: "Ada",
      is_default: true,
      created_at: "2026-04-23T10:00:00Z",
    } as unknown as PlayerResponse;

    const myOverview = {
      data: {
        players: [selectedPlayer],
        policyVersions: [],
        submissions: [],
        memberships: [],
        events: [],
      },
      loading: false,
      error: null,
      refresh: vi.fn(),
    } as unknown as MyOverviewState;

    vi.mocked(useLeagueLadders).mockReturnValue({
      data: {},
      loading: false,
      error: null,
      refresh: vi.fn(),
    } as ReturnType<typeof useLeagueLadders>);

    const data = {
      schema: null,
      envConfigs: [],
      policyVersions: [],
      games: [],
      mods: [],
      modEnvConfigs: [],
      leagues: [],
      divisions: [],
      submissions: [],
      leaguePolicyMemberships: [],
      events: [],
      rounds: [],
      pools: [],
      episodeRequests: [],
    } as unknown as V2ExplorerData;

    render(
      <V2ExplorerProvider
        value={buildContext({ selectedPlayer, myOverview, data })}
      >
        <YouTab />
      </V2ExplorerProvider>,
    );

    await waitFor(() => expect(screen.getByText("The Moment")).toBeTruthy());

    expect(
      screen.getByText(
        "No active league memberships. Join a league to see your standings.",
      ),
    ).toBeTruthy();
  });

  it("shows leaderboard when player has active membership", async () => {
    const selectedPlayer = {
      id: "player_ada",
      name: "Ada",
      is_default: true,
      created_at: "2026-04-23T10:00:00Z",
    } as unknown as PlayerResponse;

    const myOverview = {
      data: {
        players: [selectedPlayer],
        policyVersions: [],
        submissions: [],
        memberships: [
          {
            id: "lpm_active",
            is_active: true,
            is_champion: false,
            start_time: "2026-04-23T09:40:00Z",
            end_time: null,
            league: {
              id: "league_pro",
              name: "Pro League",
              game: { id: "game_arena", name: "Arena Prime" },
            },
            division: { id: "div_gold", name: "Gold", level: 1 },
            player: { id: "player_ada", name: "Ada" },
            policy_version: {
              id: "pv_ranked",
              label: "ranked-policy:v3",
              policy: { id: "p_ranked", name: "ranked-policy" },
            },
          },
        ],
        events: [],
      },
      loading: false,
      error: null,
      refresh: vi.fn(),
    } as unknown as MyOverviewState;

    vi.mocked(useLeagueLadders).mockReturnValue({
      data: { league_pro: [{ id: "div_gold", name: "Gold", member_count: 2 }] },
      loading: false,
      error: null,
      refresh: vi.fn(),
    } as ReturnType<typeof useLeagueLadders>);

    const data = {
      schema: null,
      envConfigs: [],
      policyVersions: [],
      games: [],
      mods: [],
      modEnvConfigs: [],
      leagues: [
        {
          id: "league_pro",
          name: "Pro League",
          game: { id: "game_arena", name: "Arena Prime" },
        },
      ],
      divisions: [
        {
          id: "div_gold",
          name: "Gold",
          level: 1,
          league: { id: "league_pro" },
        },
      ],
      submissions: [],
      leaguePolicyMemberships: [],
      events: [],
      rounds: [],
      pools: [],
      episodeRequests: [],
    } as unknown as V2ExplorerData;

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify([
          {
            policy_version_id: "pv_ranked",
            policy_label: "ranked-policy:v3",
            player_id: "player_ada",
            player_name: "Ada",
            avg_score: 42.5,
            rounds_played: 3,
            best_rank: 1,
            recent_rounds: [],
          },
          {
            policy_version_id: "pv_other",
            policy_label: "rival:v1",
            player_id: "player_bob",
            player_name: "Bob",
            avg_score: 38.2,
            rounds_played: 3,
            best_rank: 2,
            recent_rounds: [],
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(
      <V2ExplorerProvider
        value={buildContext({ selectedPlayer, myOverview, data })}
      >
        <YouTab />
      </V2ExplorerProvider>,
    );

    await waitFor(() => expect(screen.getByText("The Moment")).toBeTruthy());

    await waitFor(() => expect(screen.getByText("42.50")).toBeTruthy());
    expect(screen.getByText("Ada")).toBeTruthy();
    expect(screen.getByText("Pro League")).toBeTruthy();
    expect(screen.getAllByText("Gold").length).toBeGreaterThan(0);
  });
});
