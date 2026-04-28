// @vitest-environment jsdom

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PlayerResponse } from "@observatory/lib/api";

import { type MyOverviewState, V2ExplorerProvider } from "./V2ExplorerContext";
import type { V2ExplorerData } from "./types";
import { YouTab } from "./YouTab";
import { useLeagueLadders } from "./hooks/useLeagueLadders";

vi.mock("./hooks/useLeagueLadders", () => ({
  useLeagueLadders: vi.fn(),
}));

describe("YouTab", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows actual competition events instead of submission history", async () => {
    const refreshData = vi.fn(async () => {});
    const setActiveTab = vi.fn();
    const setDetailView = vi.fn();
    const selectedPlayer = {
      id: "player_ada",
      name: "Ada",
      is_default: false,
      created_at: "2026-04-23T10:00:00Z",
    } as unknown as PlayerResponse;
    const defaultPlayer = {
      id: "player_turing",
      name: "Turing",
      is_default: true,
      created_at: "2026-04-23T11:00:00Z",
    } as unknown as PlayerResponse;
    const policyVersions = [
      ...Array.from({ length: 14 }, (_, index) => ({
        policy_version_id: `policy_version_ada_${index + 1}`,
        policy_id: `policy_ada_${index + 1}`,
        policy_name: `ada-policy-${index + 1}`,
        version: index + 1,
        player_id: selectedPlayer.id,
        player_name: selectedPlayer.name,
        created_at: `2026-04-23T12:${String(index).padStart(2, "0")}:00Z`,
      })),
      {
        policy_version_id: "policy_version_unbound_1",
        policy_id: "policy_unbound_1",
        policy_name: "unbound-policy-1",
        version: 1,
        player_id: null,
        player_name: null,
        created_at: "2026-04-23T12:40:00Z",
      },
      {
        policy_version_id: "policy_version_turing_1",
        policy_id: "policy_turing_1",
        policy_name: "turing-policy-1",
        version: 1,
        player_id: "player_turing",
        player_name: "Turing",
        created_at: "2026-04-23T12:30:00Z",
      },
    ];

    const myOverview = {
      data: {
        players: [selectedPlayer, defaultPlayer],
        policyVersions,
        submissions: [
          {
            id: "sub_submission_only",
            status: "processing",
            created_at: "2026-04-23T09:55:00Z",
            league: {
              id: "league_pro",
              name: "Pro League",
            },
            player: { id: "player_ada", name: "Ada" },
            policy_version: {
              id: "policy_version_submission_only",
              label: "submission-only:v12",
              policy: { id: "policy_submission_only", name: "submission-only" },
            },
          },
        ],
        memberships: [
          {
            id: "lpm_active",
            is_active: true,
            is_champion: true,
            start_time: "2026-04-23T09:40:00Z",
            end_time: null,
            league: {
              id: "league_pro",
              name: "Pro League",
              game: { id: "game_arena", name: "Arena Prime" },
            },
            division: {
              id: "div_gold",
              name: "Gold",
              level: 1,
            },
            player: { id: "player_ada", name: "Ada" },
            policy_version: {
              id: "policy_version_ranked",
              label: "ranked-policy:v3",
              policy: { id: "policy_ranked", name: "ranked-policy" },
            },
          },
        ],
        events: [
          {
            id: "event_player_placement",
            event_type: "league_policy_membership_placed",
            audience: "player",
            user_id: "ada@example.com",
            player: { id: "player_ada", name: "Ada" },
            policy_version: {
              id: "policy_version_ranked",
              label: "ranked-policy:v3",
            },
            league: { id: "league_pro", name: "Pro League" },
            division: { id: "div_gold", name: "Gold", level: 1 },
            round_id: null,
            league_policy_membership_id: "lpm_active",
            submission_id: "sub_submission_only",
            headline: "Ada placed into Gold",
            summary: "ranked-policy:v3 entered Pro League.",
            payload: {
              league_id: "league_pro",
              league_name: "Pro League",
              division_id: "div_gold",
              division_name: "Gold",
              league_policy_membership_id: "lpm_active",
              submission_id: "sub_submission_only",
              policy_version_id: "policy_version_ranked",
              policy_label: "ranked-policy:v3",
              player_id: "player_ada",
              player_name: "Ada",
            },
            created_at: "2026-04-23T10:01:00Z",
          },
        ],
      },
      loading: false,
      error: null,
      refresh: vi.fn(),
    } as unknown as MyOverviewState;

    vi.mocked(useLeagueLadders).mockReturnValue({
      data: {
        league_pro: [{ id: "div_gold", name: "Gold", member_count: 12 }],
      },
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
        {
          id: "league_open",
          name: "Open League",
          game: { id: "game_arena", name: "Arena Prime" },
        },
      ],
      divisions: [
        {
          id: "div_gold",
          name: "Gold",
          level: 1,
          league: { id: "league_pro", name: "Pro League" },
        },
      ],
      submissions: [],
      leaguePolicyMemberships: [],
      events: [
        {
          id: "event_round_completed",
          event_type: "round_completed",
          audience: "public",
          user_id: null,
          player: null,
          policy_version: null,
          league: { id: "league_pro", name: "Pro League" },
          division: { id: "div_gold", name: "Gold", level: 1 },
          round_id: "round_3",
          league_policy_membership_id: null,
          submission_id: null,
          headline: "Gold round #3 completed",
          summary: "2 policies scored; 1 moved up.",
          payload: {
            league_id: "league_pro",
            league_name: "Pro League",
            division_id: "div_gold",
            division_name: "Gold",
            round_id: "round_3",
            round_number: 3,
            result_count: 2,
            ranking_shifts: [],
          },
          created_at: "2026-04-23T10:02:00Z",
        },
        {
          id: "event_other_round",
          event_type: "round_completed",
          audience: "public",
          user_id: null,
          player: null,
          policy_version: null,
          league: { id: "league_other", name: "Other League" },
          division: { id: "div_other", name: "Silver", level: 2 },
          round_id: "round_other",
          league_policy_membership_id: null,
          submission_id: null,
          headline: "Silver round #8 completed",
          summary: "3 policies scored; rankings unchanged.",
          payload: {
            league_id: "league_other",
            league_name: "Other League",
            division_id: "div_other",
            division_name: "Silver",
            round_id: "round_other",
            round_number: 8,
            result_count: 3,
            ranking_shifts: [],
          },
          created_at: "2026-04-23T10:03:00Z",
        },
      ],
      rounds: [],
      pools: [],
      episodeRequests: [],
    } as unknown as V2ExplorerData;

    render(
      <V2ExplorerProvider
        value={{
          data,
          myOverview,
          selectedPlayer,
          selectedPlayerId: selectedPlayer.id,
          setSelectedPlayerId: vi.fn(),
          refreshData,
          setActiveTab,
          setDetailView,
          expandedRoundIds: new Set(),
          setExpandedRoundIds: vi.fn(),
        }}
      >
        <YouTab />
      </V2ExplorerProvider>,
    );

    await waitFor(() =>
      expect(screen.getByText("Gold round #3 completed")).toBeTruthy(),
    );

    const standingsHeading = screen.getByText("Your Standings");
    const standingsRail = standingsHeading.closest(
      '[data-testid="you-standings-rail"]',
    );
    expect(standingsRail).toBeTruthy();
    expect((standingsRail as HTMLElement).className).toContain(
      "lg:col-start-2",
    );
    const playersPanel = screen.getByTestId("your-players-panel");
    expect(within(playersPanel).getByText("Your players")).toBeTruthy();
    expect(within(playersPanel).getByText("Default")).toBeTruthy();
    const adaLink = within(playersPanel).getByRole("link", { name: /Ada/ });
    expect(adaLink.getAttribute("href")).toBe(
      "/observatory/v2#tab=you&detail=player:player_ada",
    );
    fireEvent.click(adaLink);
    expect(setDetailView).toHaveBeenCalledWith({
      type: "player",
      id: "player_ada",
    });

    const uploadedPolicies = screen.getByTestId("your-policies-panel");
    expect(within(uploadedPolicies).getByText("Your policies")).toBeTruthy();
    expect(
      within(uploadedPolicies).queryByText("Uploaded Policies"),
    ).toBeNull();
    expect(within(uploadedPolicies).getByText("15 policies")).toBeTruthy();
    expect(within(uploadedPolicies).getByText("Created")).toBeTruthy();
    expect(within(uploadedPolicies).queryByText("Scope")).toBeNull();
    expect(
      within(uploadedPolicies).getByText("unbound-policy-1:v1"),
    ).toBeTruthy();
    expect(
      within(uploadedPolicies).getByText("ada-policy-14:v14"),
    ).toBeTruthy();
    expect(within(uploadedPolicies).queryByText("ada-policy-1:v1")).toBeNull();
    expect(
      within(uploadedPolicies).getByText("Showing 1-12 of 15"),
    ).toBeTruthy();
    fireEvent.click(
      within(uploadedPolicies).getByRole("button", { name: "Next" }),
    );
    expect(within(uploadedPolicies).getByText("ada-policy-1:v1")).toBeTruthy();
    fireEvent.change(
      within(uploadedPolicies).getByLabelText("Search your policies"),
      {
        target: { value: "ada-policy-3" },
      },
    );
    expect(within(uploadedPolicies).getByText("ada-policy-3:v3")).toBeTruthy();
    expect(
      within(uploadedPolicies).queryByText("turing-policy-1:v1"),
    ).toBeNull();
    expect(screen.queryByText("Upload a policy first to submit")).toBeNull();
    expect(
      within(standingsRail as HTMLElement).getByRole("button", {
        name: /Search policies\.\.\.Browse/,
      }),
    ).toBeTruthy();
    const submitLeagueButton = within(standingsRail as HTMLElement).getByRole(
      "button",
      { name: "Submit to League" },
    ) as HTMLButtonElement;
    expect(submitLeagueButton.disabled).toBe(true);
    expect(
      screen.queryByText("Create a policy and submit it below"),
    ).toBeNull();
    expect(screen.getByText("Ada placed into Gold")).toBeTruthy();
    expect(
      screen.getByText("2 players scored; division rankings were unchanged."),
    ).toBeTruthy();
    expect(screen.queryByText("2 policies scored; 1 moved up.")).toBeNull();
    expect(screen.queryByText("submission-only:v12 · Pro League")).toBeNull();
    expect(screen.queryByText("Cold-start match running")).toBeNull();
    expect(screen.queryByText("Silver round #8 completed")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "View round →" }));
    expect(setActiveTab).toHaveBeenCalledWith("rounds");
    expect(setDetailView).toHaveBeenCalledWith({
      type: "round",
      id: "round_3",
    });
  });
});
