// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { V2EpisodeRequestRow } from "@observatory/lib/api";

import { type MyOverviewState, V2ExplorerProvider } from "../V2ExplorerContext";
import type { V2ExplorerData } from "../types";
import { EpisodeCard } from "./EpisodeCard";

function renderEpisodeCard(ep: V2EpisodeRequestRow, interactive = false) {
  const setDetailView = vi.fn();
  const data = {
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
    episodeRequests: [ep],
  } as unknown as V2ExplorerData;

  const myOverview = {
    data: null,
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
        selectedPlayer: null,
        selectedPlayerId: null,
        setSelectedPlayerId: vi.fn(),
        refreshData: vi.fn(async () => {}),
        roundsHasMore: false,
        loadingMoreRounds: false,
        loadMoreRounds: vi.fn(async () => []),
        setActiveTab: vi.fn(),
        setDetailView,
        expandedRoundIds: new Set(),
        setExpandedRoundIds: vi.fn(),
      }}
    >
      <EpisodeCard ep={ep} interactive={interactive} />
    </V2ExplorerProvider>,
  );
  return { setDetailView };
}

describe("EpisodeCard", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("renders participants from the episode request payload when policyVersions is empty", () => {
    const ep = {
      id: "ereq_123",
      requester_user_id: "user-1",
      pool_id: null,
      mod_id: "mod_1",
      mod_name: "Arena Prime",
      env_config_id: "550e8400-e29b-41d4-a716-446655440000",
      env_config_name: "four-agent",
      seed: 42,
      assignments: [0, 0, 1, 1],
      max_steps: null,
      status: "completed",
      policy_version_ids: [
        "550e8400-e29b-41d4-a716-446655440001",
        "550e8400-e29b-41d4-a716-446655440002",
      ],
      participants: [
        {
          position: 0,
          policy_version_id: "550e8400-e29b-41d4-a716-446655440001",
          policy_id: "550e8400-e29b-41d4-a716-446655440011",
          policy_name: "ranked-alpha",
          version: 7,
          player_id: "ply_alpha",
          player_name: "Ada",
        },
        {
          position: 1,
          policy_version_id: "550e8400-e29b-41d4-a716-446655440002",
          policy_id: "550e8400-e29b-41d4-a716-446655440012",
          policy_name: "ranked-beta",
          version: 3,
          player_id: null,
          player_name: null,
        },
      ],
      job_id: null,
      episode_id: null,
      scores: [
        {
          policy_version_id: "550e8400-e29b-41d4-a716-446655440001",
          score: 0.25,
        },
        {
          policy_version_id: "550e8400-e29b-41d4-a716-446655440002",
          score: 0.75,
        },
      ],
      created_at: "2026-04-24T10:00:00Z",
    } as V2EpisodeRequestRow;

    renderEpisodeCard(ep);

    expect(screen.getByText("Ada")).toBeTruthy();
    expect(screen.getByText("ranked-alpha:v7")).toBeTruthy();
    expect(screen.getByText("ranked-beta:v3")).toBeTruthy();
    expect(screen.getAllByText("2 agents")).toHaveLength(2);
    expect(screen.queryByText("550e8400-e29")).toBeNull();
  });

  it("links directly to the coworld replay without opening the episode detail", () => {
    const ep = {
      id: "ereq_123",
      requester_user_id: "user-1",
      pool_id: null,
      mod_id: null,
      mod_name: null,
      env_config_id: "550e8400-e29b-41d4-a716-446655440000",
      env_config_name: "coworld-among-them",
      coworld_id: "cow_123",
      seed: 42,
      assignments: [0],
      max_steps: null,
      status: "completed",
      policy_version_ids: ["550e8400-e29b-41d4-a716-446655440001"],
      participants: [],
      job_id: "550e8400-e29b-41d4-a716-446655440010",
      episode_id: "550e8400-e29b-41d4-a716-446655440020",
      replay_url: "s3://bucket/replay.rep",
      scores: [],
      created_at: "2026-04-24T10:00:00Z",
    } as V2EpisodeRequestRow;

    const { setDetailView } = renderEpisodeCard(ep, true);

    const replay = screen.getByRole("link", { name: "Replay" });
    expect(replay.getAttribute("href")).toBe(
      "/observatory/coworld-replays/cow_123?replay_uri=s3%3A%2F%2Fbucket%2Freplay.rep",
    );

    fireEvent.click(replay);

    expect(setDetailView).not.toHaveBeenCalled();
  });
});
