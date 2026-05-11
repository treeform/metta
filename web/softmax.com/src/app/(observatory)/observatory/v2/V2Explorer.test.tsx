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

import { AppContext } from "@observatory-app/AppContext";

import { V2Explorer } from "./V2Explorer";

const FETCH_RESPONSES = new Map<string, unknown>([
  ["/api/observatory/v2/schema?include_counts=true", { tables: [] }],
  ["/api/observatory/players", []],
  [
    "/api/observatory/v2/env-configs?limit=200",
    [
      {
        id: "env-1",
        name: "four_score_32agents",
        compat_version: "compat",
        num_agents: 32,
        created_at: "2026-04-09T00:00:00Z",
      },
    ],
  ],
  ["/api/observatory/v2/policy-versions?limit=200", []],
  ["/api/observatory/v2/policy-versions?limit=200&mine=true", []],
  [
    "/api/observatory/v2/games",
    [
      {
        id: "game-1",
        name: "Arena Prime",
        slug: "arena-prime",
        description: null,
        owner_user_id: "user-1",
        notes: null,
        created_at: "2026-04-09T00:00:00Z",
      },
    ],
  ],
  ["/api/observatory/v2/mods", []],
  ["/api/observatory/v2/mod-env-configs", []],
  ["/api/observatory/v2/leagues", []],
  ["/api/observatory/v2/divisions", []],
  ["/api/observatory/v2/league-submissions", []],
  ["/api/observatory/v2/league-policy-memberships", []],
  ["/api/observatory/v2/competition-events?audience=public&limit=50", []],
  [
    "/api/observatory/v2/rounds?limit=200",
    { entries: [], total_count: 0, limit: 200, offset: 0 },
  ],
  ["/api/observatory/v2/pools?limit=200", []],
  ["/api/observatory/v2/episode-requests?limit=200", []],
]);

const DIVISION_DETAIL_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  [
    "/api/observatory/v2/leagues",
    [
      {
        id: "league-1",
        name: "Public League",
        slug: "public-league",
        game: { id: "game-1", name: "AmongThem", slug: "amongthem" },
        description: null,
        created_at: "2026-04-09T00:00:00Z",
      },
    ],
  ],
  [
    "/api/observatory/v2/divisions",
    [
      {
        id: "division-1",
        name: "Bronze",
        level: 1,
        description: null,
        commissioner_description: null,
        league: { id: "league-1", name: "Public League" },
      },
    ],
  ],
  [
    "/api/observatory/v2/league-policy-memberships",
    [
      {
        id: "membership-1",
        division: { id: "division-1", name: "Bronze", level: 1 },
        is_active: true,
        is_champion: false,
        player: { id: "player-1", name: "External Player" },
        policy_version: { id: "policy-1", label: "Public Policy" },
        start_time: "2026-04-09T00:00:00Z",
      },
    ],
  ],
  [
    "/api/observatory/v2/divisions/division-1/leaderboard?include_recent_rounds=200",
    [],
  ],
  [
    "/api/observatory/v2/rounds?division_id=division-1&limit=200&offset=0",
    { entries: [], total_count: 0, limit: 200, offset: 0 },
  ],
  [
    "/api/observatory/v2/league-policy-memberships?division_id=division-1&limit=200",
    [
      {
        id: "membership-1",
        division: { id: "division-1", name: "Bronze", level: 1 },
        is_active: true,
        is_champion: false,
        player: { id: "player-1", name: "External Player" },
        policy_version: { id: "policy-1", label: "Public Policy" },
        start_time: "2026-04-09T00:00:00Z",
      },
    ],
  ],
]);

const LEAGUE_DETAIL_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  [
    "/api/observatory/v2/leagues",
    [
      {
        id: "league-1",
        name: "Public League",
        slug: "public-league",
        game: {
          id: "game-1",
          name: "Arena Prime",
          slug: "arena-prime",
          description: null,
          owner_user_id: "user-1",
          notes: null,
          created_at: "2026-04-09T00:00:00Z",
        },
        mod: {
          id: "mod-1",
          name: "Standard Mod",
          slug: "standard-mod",
          description: null,
          owner_user_id: "user-1",
          notes: null,
          game: {
            id: "game-1",
            name: "Arena Prime",
            slug: "arena-prime",
            description: null,
            owner_user_id: "user-1",
            notes: null,
            created_at: "2026-04-09T00:00:00Z",
          },
          created_at: "2026-04-09T00:00:00Z",
        },
        description: null,
        commissioner_key: "round_robin",
        commissioner_config: null,
        rules: null,
        public: true,
        hidden: false,
        notes: null,
        created_at: "2026-04-09T00:00:00Z",
      },
    ],
  ],
  ["/api/observatory/v2/league-submissions?league_id=league-1&limit=200", []],
  [
    "/api/observatory/v2/league-policy-memberships?league_id=league-1&limit=200",
    [],
  ],
]);

const COWORLD_RESPONSE = {
  id: "cow_123",
  name: "paintarena",
  version: "0.1.0",
  manifest_hash: "sha256:digest",
  size_bytes: 2048,
  created_at: "2026-05-08T12:00:00Z",
  manifest: {
    game: {
      name: "paintarena",
      version: "0.1.0",
      description: "Paintarena world",
      owner: "regular@example.com",
      runnable: {
        type: "game",
        image: "example.com/cogames/paintarena@sha256:game",
      },
      protocols: {
        player: "https://example.com/player.md",
        global: "https://example.com/global.md",
      },
    },
    player: [
      {
        id: "painter",
        name: "Painter",
        description: "Paints tiles",
        type: "player",
        image: "example.com/cogames/painter@sha256:player",
      },
    ],
    variants: [
      {
        id: "default",
        name: "Default",
        description: "Default variant",
      },
    ],
  },
};

const COWORLD_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/coworlds?limit=200", [COWORLD_RESPONSE]],
  ["/api/observatory/v2/coworlds/cow_123", COWORLD_RESPONSE],
]);

const ORDERED_LEAGUES = [
  {
    id: "league-old",
    name: "Aardvark League",
    slug: "aardvark-league",
    game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
    mod: { id: "mod-1", name: "Arena Mod", slug: "arena-mod" },
    description: null,
    commissioner_key: "arena",
    commissioner_config: null,
    rules: null,
    public: true,
    hidden: false,
    notes: null,
    created_at: "2026-04-09T00:00:00Z",
  },
  {
    id: "league-new",
    name: "Zulu League",
    slug: "zulu-league",
    game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
    mod: { id: "mod-1", name: "Arena Mod", slug: "arena-mod" },
    description: null,
    commissioner_key: "arena",
    commissioner_config: null,
    rules: null,
    public: true,
    hidden: false,
    notes: null,
    created_at: "2026-04-11T00:00:00Z",
  },
  {
    id: "league-middle",
    name: "Middle League",
    slug: "middle-league",
    game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
    mod: { id: "mod-1", name: "Arena Mod", slug: "arena-mod" },
    description: null,
    commissioner_key: "arena",
    commissioner_config: null,
    rules: null,
    public: true,
    hidden: false,
    notes: null,
    created_at: "2026-04-10T00:00:00Z",
  },
];

const COWORLD_EPISODE_REQUEST = {
  id: "ereq_123",
  requester_user_id: "debug_user_id",
  pool_id: null,
  mod_id: null,
  mod_name: null,
  env_config_id: "env-coworld",
  env_config_name: "coworld_paintarena_default",
  coworld_id: "cow_123",
  seed: 42,
  assignments: [0],
  max_steps: 100,
  status: "completed",
  policy_version_ids: [],
  participants: [],
  job_id: "job-123",
  episode_id: "episode-123",
  scores: [],
  created_at: "2026-05-08T12:00:00Z",
};

const COWORLD_EPISODE_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/episode-requests?limit=200", [COWORLD_EPISODE_REQUEST]],
]);

const LEAGUES_ORDER_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/leagues", ORDERED_LEAGUES],
]);

const YOU_AVAILABLE_LEAGUES_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  [
    "/api/observatory/players",
    [{ id: "player-1", name: "Test Player", is_default: true }],
  ],
  ["/api/observatory/v2/policy-versions?limit=200&mine=true", []],
  ["/api/observatory/v2/league-submissions?player_id=player-1", []],
  ["/api/observatory/v2/league-policy-memberships?player_id=player-1", []],
  [
    "/api/observatory/v2/competition-events?audience=player&player_id=player-1&limit=50",
    [],
  ],
  ["/api/observatory/v2/leagues", ORDERED_LEAGUES],
  ["/api/observatory/v2/leagues/league-old/division-ladder", []],
  ["/api/observatory/v2/leagues/league-new/division-ladder", []],
  ["/api/observatory/v2/leagues/league-middle/division-ladder", []],
]);

const GAME_DETAIL_SUBMIT_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  [
    "/api/observatory/v2/mods",
    [
      {
        id: "mod-1",
        name: "Smoke Test",
        slug: "smoke-test",
        description: "Single-env smoke test mod.",
        owner_user_id: "user-1",
        notes: null,
        game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
        created_at: "2026-04-09T00:00:00Z",
      },
      {
        id: "mod-2",
        name: "Self Play",
        slug: "self-play",
        description: "Eight-player self-play mod.",
        owner_user_id: "user-1",
        notes: null,
        game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
        created_at: "2026-04-10T00:00:00Z",
      },
    ],
  ],
  [
    "/api/observatory/v2/leagues",
    [
      {
        id: "league-1",
        name: "First League",
        slug: "first-league",
        game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
        description: null,
        created_at: "2026-04-09T00:00:00Z",
      },
      {
        id: "league-2",
        name: "Second League",
        slug: "second-league",
        game: { id: "game-1", name: "Arena Prime", slug: "arena-prime" },
        description: null,
        created_at: "2026-04-10T00:00:00Z",
      },
    ],
  ],
]);

function stubLocalStorage() {
  const values = new Map<string, string>();
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    value: {
      getItem: vi.fn((key: string) => values.get(key) ?? null),
      setItem: vi.fn((key: string, value: string) => {
        values.set(key, value);
      }),
      removeItem: vi.fn((key: string) => {
        values.delete(key);
      }),
      clear: vi.fn(() => {
        values.clear();
      }),
    },
  });
}

function stubFetch(responses = FETCH_RESPONSES) {
  const fetchMock = vi.fn((input: string | URL | Request) => {
    const url = typeof input === "string" ? input : input.toString();
    const body = responses.get(url);
    if (body === undefined) {
      throw new Error(`Unexpected fetch: ${url}`);
    }
    return Promise.resolve({
      ok: true,
      json: async () => body,
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderExplorer(isSoftmaxTeamMember = true, repo = {} as never) {
  return render(
    <AppContext.Provider
      value={{
        repo,
        apiBaseUrl: "https://api.example.com",
        userName: "Test User",
        isSoftmaxTeamMember,
        isActuallySoftmaxTeamMember: isSoftmaxTeamMember,
        isSoftmaxAdmin: false,
        isActuallySoftmaxAdmin: false,
        actAsExternal: false,
        toggleActAsExternal: vi.fn(),
      }}
    >
      <V2Explorer />
    </AppContext.Provider>,
  );
}

describe("V2Explorer", () => {
  afterEach(() => {
    cleanup();
    window.location.hash = "";
    window.localStorage.clear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renders the Softmax Dashboard shell and reveals the round creation form", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch();

    const { container } = renderExplorer();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));

    const shell = container.firstElementChild;
    if (!(shell instanceof HTMLElement)) {
      throw new Error("Expected the v2 shell root element.");
    }
    expect(shell.classList.contains("observatory-v2")).toBe(true);
    expect(screen.queryByText("Observatory")).toBeNull();
    expect(screen.queryByRole("button", { name: /Divisions/ })).toBeNull();

    const aside = container.querySelector("aside");
    if (!(aside instanceof HTMLElement)) {
      throw new Error("Expected the v2 sidebar.");
    }
    expect(within(aside).getByText("Admin")).toBeTruthy();
    const navLabels = within(aside)
      .getAllByRole("button")
      .map((button) =>
        button.textContent?.replace(/\d+/g, "").replace(/\s+/g, " ").trim(),
      )
      .filter((label) => label && label !== "Refresh data");
    expect(navLabels).toEqual([
      "You",
      "Leagues",
      "XP Requests",
      "My worlds",
      "Overview",
      "Relationship Map",
    ]);

    // Rounds is no longer a top-level tab in the sidebar; reach it via the hash.
    window.location.hash = "#tab=rounds";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /Create round/ })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole("button", { name: /Create round/ }));

    await waitFor(() =>
      expect(screen.getAllByRole("combobox").length).toBeGreaterThan(0),
    );
  });

  it("hides the admin nav group for external users", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch();

    const { container } = renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));

    const aside = container.querySelector("aside");
    if (!(aside instanceof HTMLElement)) {
      throw new Error("Expected the v2 sidebar.");
    }

    expect(within(aside).queryByText("Admin")).toBeNull();
    expect(
      within(aside).queryByRole("button", { name: /Overview/ }),
    ).toBeNull();
    expect(
      within(aside).queryByRole("button", { name: /Relationship Map/ }),
    ).toBeNull();
    expect(
      within(aside).queryByRole("button", { name: /Refresh data/ }),
    ).toBeNull();
  });

  it("shows my worlds and opens a Coworld detail view", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(COWORLD_RESPONSES);

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));
    fireEvent.click(screen.getByRole("button", { name: /My worlds/ }));

    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /paintarena:0.1.0/ }),
      ).toBeTruthy(),
    );
    expect(fetchMock).toHaveBeenCalledTimes(17);
    fireEvent.click(screen.getByRole("button", { name: /paintarena:0.1.0/ }));

    await waitFor(() =>
      expect(screen.getByText("Paintarena world")).toBeTruthy(),
    );
    expect(fetchMock).toHaveBeenCalledTimes(18);
    expect(screen.getByText("sha256:digest")).toBeTruthy();
    expect(
      screen.getAllByText("example.com/cogames/paintarena@sha256:game"),
    ).toHaveLength(2);
  });

  it("links Coworld episode requests to the hosted replay page", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(COWORLD_EPISODE_RESPONSES);
    const repo = {
      queryEpisodes: vi.fn().mockResolvedValue({
        episodes: [
          {
            id: "episode-123",
            replay_url: "https://replays.example.com/replay.json.z",
            thumbnail_url: null,
            attributes: {},
            eval_task_id: null,
            created_at: "2026-05-08T12:05:00Z",
            tags: {},
            avg_rewards: {},
            job_id: "job-123",
          },
        ],
      }),
    };
    window.location.hash = "#tab=leagues&detail=episode-request:ereq_123";

    renderExplorer(false, repo as never);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));
    await waitFor(() =>
      expect(repo.queryEpisodes).toHaveBeenCalledWith({
        episode_ids: ["episode-123"],
        limit: 1,
        offset: 0,
      }),
    );
    expect(fetchMock).toHaveBeenCalledTimes(16);
    expect(
      screen.getByRole("link", { name: "Open Viewer" }).getAttribute("href"),
    ).toBe(
      `/observatory/coworld-replays/${encodeURIComponent("cow_123")}?replay_uri=${encodeURIComponent("https://replays.example.com/replay.json.z")}`,
    );
    expect(screen.getByRole("link", { name: "Download Replay" })).toBeTruthy();
    expect(screen.queryByTitle("Coworld replay")).toBeNull();
    expect(
      screen.queryByText(
        "uv run cogames coworld replay cow_123 https://replays.example.com/replay.json.z",
      ),
    ).toBeNull();
  });

  it("orders leagues newest first on the leagues tab", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(LEAGUES_ORDER_RESPONSES);
    window.location.hash = "#tab=leagues";

    const { container } = renderExplorer();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));
    await screen.findByText("Zulu League");

    const leagueCards = Array.from(
      container.querySelectorAll("article[role='button']"),
    );
    expect(
      leagueCards.map((card) => card.querySelector("button")?.textContent),
    ).toEqual(["Zulu League", "Middle League", "Aardvark League"]);
  });

  it("orders available You tab leagues newest first", async () => {
    stubLocalStorage();
    stubFetch(YOU_AVAILABLE_LEAGUES_RESPONSES);

    const { container } = renderExplorer(false);

    await screen.findByText("Available leagues");
    await screen.findByText("Zulu League");

    const availableHeading = screen.getByText("Available leagues");
    const availableList = availableHeading.nextElementSibling;
    if (!(availableList instanceof HTMLElement)) {
      throw new Error("Expected the available leagues list.");
    }

    expect(
      Array.from(availableList.children).map(
        (row) => row.querySelector("span")?.textContent,
      ),
    ).toEqual(["Zulu League", "Middle League", "Aardvark League"]);
    expect(container.querySelector(".observatory-v2")).toBeTruthy();
  });

  it("shows a league submission prompt on game detail", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(GAME_DETAIL_SUBMIT_RESPONSES);
    window.location.hash = "#tab=leagues&detail=game:game-1";

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));
    expect(screen.getByRole("button", { name: "Games" })).toBeTruthy();
    expect(screen.getByText("Mods")).toBeTruthy();
    expect(screen.getAllByText("Submit to League").length).toBeGreaterThan(0);

    const leagueSelect = screen.getByRole("combobox", { name: "League" });
    expect(
      within(leagueSelect).getByRole("option", { name: "First League" }),
    ).toBeTruthy();
    expect(
      within(leagueSelect).getByRole("option", { name: "Second League" }),
    ).toBeTruthy();
    expect(screen.getByText("Browse")).toBeTruthy();
  });

  it("keeps external users out of admin hash tabs", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch();

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));

    window.location.hash = "#tab=rounds";
    window.dispatchEvent(new HashChangeEvent("hashchange"));

    await waitFor(() => expect(window.location.hash).toBe("#tab=you"));
    expect(screen.queryByRole("button", { name: /Create round/ })).toBeNull();

    window.location.hash = "#tab=relationship-map";
    window.dispatchEvent(new HashChangeEvent("hashchange"));

    await waitFor(() => expect(window.location.hash).toBe("#tab=you"));
    expect(screen.queryByText("Generated from the live v2 schema")).toBeNull();
  });

  it("shows division detail for external users", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(DIVISION_DETAIL_RESPONSES);

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(16));

    window.location.hash = "#tab=leagues&detail=division:division-1";
    window.dispatchEvent(new HashChangeEvent("hashchange"));

    await waitFor(() =>
      expect(screen.getAllByText("Bronze").length).toBeGreaterThan(0),
    );
    await waitFor(() =>
      expect(screen.getAllByText("Submit to League").length).toBeGreaterThan(0),
    );
    expect(screen.getByText("Browse")).toBeTruthy();
  });

  it("shows the full league detail breadcrumb trail", async () => {
    stubLocalStorage();
    stubFetch(LEAGUE_DETAIL_RESPONSES);
    window.location.hash = "#tab=leagues&detail=league:league-1";

    const { container } = renderExplorer(false);

    await waitFor(() =>
      expect(
        screen.getByRole("heading", { name: "Public League" }),
      ).toBeTruthy(),
    );

    const breadcrumbs = container.querySelector("main nav");
    if (!(breadcrumbs instanceof HTMLElement)) {
      throw new Error("Expected league detail breadcrumbs.");
    }
    expect(
      within(breadcrumbs)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["Leagues", "Arena Prime"]);
    expect(within(breadcrumbs).getByText("Public League")).toBeTruthy();
  });
});
