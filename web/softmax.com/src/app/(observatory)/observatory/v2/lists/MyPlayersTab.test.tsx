// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type {
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  PlayerResponse,
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { type MyOverviewState, V2ExplorerProvider } from "../V2ExplorerContext";
import type { V2ExplorerData } from "../types";
import { MyPlayersTab } from "./MyPlayersTab";

const PLAYER_ONE = {
  id: "player-1",
  name: "Default Player",
  is_default: true,
  avatar_url: null,
  created_at: "2026-04-01T00:00:00Z",
} as PlayerResponse;

const PLAYER_TWO = {
  id: "player-2",
  name: "Second Player",
  is_default: false,
  avatar_url: null,
  created_at: "2026-04-02T00:00:00Z",
} as PlayerResponse;

const LEAGUE = {
  id: "league-1",
  name: "Arena League",
  slug: "arena-league",
  game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
  description: null,
  created_at: "2026-04-01T00:00:00Z",
} as LeaguePublic;

function policyVersion(
  overrides: Partial<V2PolicyVersionRow> = {},
): V2PolicyVersionRow {
  return {
    policy_version_id: "policy-version-1",
    policy_id: "policy-1",
    policy_name: "Arena Policy",
    version: 1,
    player_id: PLAYER_ONE.id,
    created_at: "2026-04-03T00:00:00Z",
    ...overrides,
  } as V2PolicyVersionRow;
}

function episodeRequest(
  overrides: Partial<V2EpisodeRequestRow> = {},
): V2EpisodeRequestRow {
  return {
    id: "episode-request-1",
    requester_user_id: "user-1",
    pool_id: null,
    mod_id: "mod-1",
    mod_name: "Arena Mod",
    env_config_id: "env-1",
    env_config_name: "arena",
    seed: 1,
    assignments: [0],
    max_steps: null,
    status: "running",
    policy_version_ids: ["policy-version-1"],
    participants: [
      {
        position: 0,
        policy_version_id: "policy-version-1",
        policy_id: "policy-1",
        policy_name: "Arena Policy",
        version: 1,
        player_id: PLAYER_ONE.id,
        player_name: PLAYER_ONE.name,
      },
    ],
    job_id: null,
    episode_id: null,
    scores: [],
    created_at: "2026-04-04T00:00:00Z",
    ...overrides,
  } as V2EpisodeRequestRow;
}

function leagueMembership(
  overrides: Partial<LeaguePolicyMembershipPublic> = {},
): LeaguePolicyMembershipPublic {
  return {
    id: "membership-1",
    is_active: true,
    is_champion: false,
    start_time: "2026-04-05T00:00:00Z",
    end_time: null,
    created_at: "2026-04-05T00:00:00Z",
    league: LEAGUE,
    division: { id: "division-1", name: "Bronze", level: 1 },
    policy_version: {
      id: "policy-version-1",
      label: "Arena Policy:v1",
      version: 1,
      policy: { id: "policy-1", name: "Arena Policy" },
    },
    player: { id: PLAYER_ONE.id, name: PLAYER_ONE.name },
    ...overrides,
  } as LeaguePolicyMembershipPublic;
}

function renderMyPlayersTab({
  players = [PLAYER_ONE],
  policyVersions = [],
  memberships = [],
  episodeRequests = [],
  dataEpisodeRequests = [],
  setActiveTab = vi.fn(),
  setSelectedPlayerId = vi.fn(),
}: {
  players?: PlayerResponse[];
  policyVersions?: V2PolicyVersionRow[];
  memberships?: LeaguePolicyMembershipPublic[];
  episodeRequests?: V2EpisodeRequestRow[];
  dataEpisodeRequests?: V2EpisodeRequestRow[];
  setActiveTab?: ReturnType<typeof vi.fn>;
  setSelectedPlayerId?: ReturnType<typeof vi.fn>;
} = {}) {
  const data = {
    schema: null,
    policyVersions: [],
    games: [],
    leagues: [LEAGUE],
    divisions: [],
    submissions: [],
    leaguePolicyMemberships: [],
    events: [],
    rounds: [],
    pools: [],
    episodeRequests: dataEpisodeRequests,
  } as V2ExplorerData;

  const myOverview = {
    data: {
      players,
      policyVersions,
      submissions: [],
      memberships,
      events: [],
      episodeRequests,
    },
    loading: false,
    error: null,
    refresh: vi.fn(),
  } as MyOverviewState;

  render(
    <V2ExplorerProvider
      value={{
        data,
        deferredLoading: false,
        myOverview,
        selectedPlayer: players[0] ?? null,
        selectedPlayerId: players[0]?.id ?? null,
        setSelectedPlayerId,
        refreshData: vi.fn(async () => {}),
        roundsHasMore: false,
        loadingMoreRounds: false,
        loadMoreRounds: vi.fn(async () => []),
        setActiveTab,
        setDetailView: vi.fn(),
        expandedRoundIds: new Set(),
        setExpandedRoundIds: vi.fn(),
      }}
    >
      <MyPlayersTab />
    </V2ExplorerProvider>,
  );

  return { setActiveTab, setSelectedPlayerId };
}

describe("MyPlayersTab", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows unassigned uploads in the player library", () => {
    renderMyPlayersTab({
      policyVersions: [
        policyVersion({
          policy_name: "Unassigned Upload",
          player_id: null,
        }),
      ],
    });

    expect(
      screen.getByRole("link", { name: "Unassigned Upload" }),
    ).toBeTruthy();
    expect(
      screen.queryByText("No policies submitted for this player."),
    ).toBeNull();
  });

  it("uses player-scoped overview episode requests for XP status", () => {
    renderMyPlayersTab({
      policyVersions: [policyVersion()],
      episodeRequests: [episodeRequest()],
      dataEpisodeRequests: [],
    });

    expect(screen.getByText("1 XP job running")).toBeTruthy();
    expect(screen.getByText("Running")).toBeTruthy();
  });

  it("selects the clicked player before switching tabs", () => {
    const { setActiveTab, setSelectedPlayerId } = renderMyPlayersTab({
      players: [PLAYER_ONE, PLAYER_TWO],
    });

    fireEvent.click(screen.getAllByRole("button", { name: "Enter League" })[1]);
    expect(setSelectedPlayerId).toHaveBeenLastCalledWith(PLAYER_TWO.id);
    expect(setActiveTab).toHaveBeenLastCalledWith("leagues");

    fireEvent.click(screen.getAllByRole("button", { name: "Generate XP" })[1]);
    expect(setSelectedPlayerId).toHaveBeenLastCalledWith(PLAYER_TWO.id);
    expect(setActiveTab).toHaveBeenLastCalledWith("episode-requests");
  });

  it("does not offer champion submission for active non-champion memberships", () => {
    renderMyPlayersTab({
      policyVersions: [policyVersion()],
      memberships: [leagueMembership()],
    });

    expect(screen.queryByRole("button", { name: "Set champion" })).toBeNull();
    expect(screen.getByText("Already entered")).toBeTruthy();
  });
});
