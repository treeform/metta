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

import { clearInFlightGets } from "./inflightRequests";
import { V2Explorer } from "./V2Explorer";
import { useV2ExplorerData } from "./useV2ExplorerData";

const FETCH_RESPONSES = new Map<string, unknown>([
  ["/api/observatory/v2/schema?include_counts=true", { tables: [] }],
  ["/api/observatory/players", []],
  ["/api/observatory/v2/policy-versions?limit=200", []],
  ["/api/observatory/v2/policy-versions?limit=200&mine=true", []],
  [
    "/api/observatory/v2/games",
    [
      {
        id: "game-1",
        name: "Arena Prime",
        slug: "arena-prime",
        coworld_name: "arena-prime",
        description: null,
        owner_user_id: "user-1",
        notes: null,
        created_at: "2026-04-09T00:00:00Z",
      },
    ],
  ],
  ["/api/observatory/v2/leagues", []],
  ["/api/observatory/v2/divisions", []],
  ["/api/observatory/v2/league-submissions", []],
  ["/api/observatory/v2/league-submissions?mine=true&limit=200", []],
  ["/api/observatory/v2/league-policy-memberships", []],
  ["/api/observatory/v2/league-policy-memberships?mine=true&limit=200", []],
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
          coworld_name: "arena-prime",
          description: null,
          owner_user_id: "user-1",
          notes: null,
          created_at: "2026-04-09T00:00:00Z",
        },
        mod: null,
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

const CANONICAL_LEAGUE_DETAIL_RESPONSES = new Map<string, unknown>([
  ...LEAGUE_DETAIL_RESPONSES,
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
          coworld_name: "arena-prime",
          coworld_id: "cow_canonical",
          description: null,
          owner_user_id: "user-1",
          notes: null,
          created_at: "2026-04-09T00:00:00Z",
        },
        mod: null,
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
]);

const COWORLD_RESPONSE = {
  id: "cow_123",
  name: "paintarena",
  version: "0.1.0",
  canonical: true,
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
        player: { type: "uri", value: "https://example.com/player.md" },
        global: { type: "uri", value: "https://example.com/global.md" },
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

const COWORLD_DETAIL_RESPONSE = {
  ...COWORLD_RESPONSE,
};
delete (COWORLD_DETAIL_RESPONSE as { created_at?: string }).created_at;

const CANONICAL_COWORLD_DETAIL_RESPONSE = {
  ...COWORLD_DETAIL_RESPONSE,
  id: "cow_canonical",
  version: "0.1.10",
};

const COWORLD_POLICY_UPLOADS = [
  {
    policy_version_id: "policy-version-1",
    policy_id: "policy-1",
    policy_name: "paintbot",
    version: 3,
    player_id: "player-1",
    player_name: "Painter",
    created_at: "2026-05-08T12:03:00Z",
  },
  ...Array.from({ length: 11 }, (_, index) => ({
    policy_version_id: `policy-version-extra-${index + 1}`,
    policy_id: `policy-extra-${index + 1}`,
    policy_name: `extra-policy-${index + 1}`,
    version: index + 1,
    player_id: "player-1",
    player_name: "Painter",
    created_at: `2026-05-08T12:${String(index + 10).padStart(2, "0")}:00Z`,
  })),
];

const COWORLD_IMAGE_UPLOADS = [
  {
    id: "img_123",
    name: "paintarena-game",
    version: 1,
    client_hash: "sha256:client",
    status: "ready",
    image_digest: "sha256:image",
    public_image_uri: "public.example.com/paintarena@sha256:image",
  },
  {
    id: "img_124",
    name: "paintarena-grader",
    version: 1,
    client_hash: "sha256:grader-client",
    status: "ready",
    image_digest: "sha256:grader-image",
    image_uri:
      "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/paintbot@sha256:grader-image",
  },
];

const COWORLD_LEAGUE = {
  id: "league-coworld",
  name: "Paintarena Daily",
  slug: "paintarena-daily",
  game: {
    id: "game-1",
    name: "Paintarena",
    slug: "paintarena",
    coworld_name: "paintarena",
  },
  mod: null,
  description: null,
  commissioner_key: "auto",
  commissioner_config: null,
  rules: null,
  public: true,
  hidden: false,
  notes: null,
  created_at: "2026-05-08T12:00:00Z",
};

const COWORLD_POLICY_MEMBERSHIPS = [
  {
    id: "membership-1",
    division: { id: "division-1", name: "Bronze", level: 1 },
    league: COWORLD_LEAGUE,
    is_active: true,
    is_champion: true,
    player: { id: "player-1", name: "Painter" },
    policy_version: {
      id: "policy-version-1",
      label: "paintbot:v3",
      version: 3,
      policy: { id: "policy-1", name: "paintbot" },
    },
    start_time: "2026-05-08T12:04:00Z",
    created_at: "2026-05-08T12:04:00Z",
  },
];

const COWORLD_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/container_images?limit=200", COWORLD_IMAGE_UPLOADS],
  [
    "/api/observatory/v2/container_images?limit=200&mine=true",
    COWORLD_IMAGE_UPLOADS,
  ],
  ["/api/observatory/v2/policy-versions?limit=200", COWORLD_POLICY_UPLOADS],
  [
    "/api/observatory/v2/policy-versions?limit=200&mine=true",
    COWORLD_POLICY_UPLOADS,
  ],
  ["/api/observatory/v2/league-submissions?limit=200", []],
  ["/api/observatory/v2/league-submissions?limit=200&mine=true", []],
  ["/api/observatory/v2/league-submissions?mine=true&limit=200", []],
  ["/api/observatory/v2/leagues", [COWORLD_LEAGUE]],
  [
    "/api/observatory/v2/league-policy-memberships?mine=true&limit=200",
    COWORLD_POLICY_MEMBERSHIPS,
  ],
  ["/api/observatory/v2/league-policy-memberships", COWORLD_POLICY_MEMBERSHIPS],
  [
    "/api/observatory/v2/league-policy-memberships?limit=200",
    COWORLD_POLICY_MEMBERSHIPS,
  ],
  [
    "/api/observatory/v2/league-policy-memberships?limit=200&mine=true",
    COWORLD_POLICY_MEMBERSHIPS,
  ],
  ["/api/observatory/v2/coworlds?limit=200", [COWORLD_RESPONSE]],
  ["/api/observatory/v2/coworlds?limit=200&mine=true", [COWORLD_RESPONSE]],
  ["/api/observatory/v2/coworlds/cow_123", COWORLD_DETAIL_RESPONSE],
]);

const ARENA_GAME = {
  id: "game-1",
  name: "Arena Prime",
  slug: "arena-prime",
  coworld_name: "arena-prime",
};

const ORDERED_LEAGUES = [
  {
    id: "league-old",
    name: "Aardvark League",
    slug: "aardvark-league",
    game: ARENA_GAME,
    mod: null,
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
    game: ARENA_GAME,
    mod: null,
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
    game: ARENA_GAME,
    mod: null,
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

function makeRound(roundNumber: number, status = "completed") {
  return {
    id: `round-${roundNumber}`,
    round_number: roundNumber,
    commissioner_key: "round_robin",
    execution_backend: "dispatch",
    round_config: {},
    round_display: null,
    status,
    error: null,
    started_at: "2026-04-09T00:00:00Z",
    completed_at: "2026-04-09T00:00:00Z",
    division: {
      id: "division-1",
      name: "Bronze",
      level: 1,
      description: null,
      commissioner_description: null,
      league: { id: "league-1", name: "Public League" },
    },
    created_at: "2026-04-09T00:00:00Z",
  };
}

function roundListResponse(
  entries: ReturnType<typeof makeRound>[],
  totalCount: number,
  offset = 0,
) {
  return { entries, total_count: totalCount, limit: 200, offset };
}

const MANY_ROUNDS = Array.from({ length: 200 }, (_, i) => makeRound(i + 1));
const MANY_COMPLETED_ROUNDS_NEXT_PAGE = Array.from({ length: 200 }, (_, i) =>
  makeRound(i + 201),
);

const MANY_ROUNDS_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/rounds?limit=200", roundListResponse(MANY_ROUNDS, 201)],
  [
    "/api/observatory/v2/rounds?limit=200&offset=200",
    roundListResponse([makeRound(201)], 201, 200),
  ],
]);

const FILTERED_ROUNDS_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/rounds?limit=200", roundListResponse(MANY_ROUNDS, 401)],
  [
    "/api/observatory/v2/rounds?limit=200&offset=200",
    roundListResponse(MANY_COMPLETED_ROUNDS_NEXT_PAGE, 401, 200),
  ],
  [
    "/api/observatory/v2/rounds?limit=200&offset=400",
    roundListResponse([makeRound(401, "failed")], 401, 400),
  ],
]);

const LEAGUES_ORDER_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/leagues", ORDERED_LEAGUES],
]);

const AMONG_THEM_GAME = {
  id: "game-among-them",
  name: "Among Them",
  slug: "among-them",
  coworld_id: "cow_a9e4f081-2524-49c9-9160-48a754fa249e",
  coworld_name: "among-them",
  description: "Suspicion under pressure.",
  owner_user_id: "user-1",
  notes: null,
  created_at: "2026-04-09T00:00:00Z",
};

const AMONG_THEM_DAILY_LEAGUE = {
  id: "league-among-them-daily",
  name: "Among Them Daily",
  slug: "among-them-daily",
  game: AMONG_THEM_GAME,
  mod: null,
  description: null,
  commissioner_key: "coworld_self_play",
  commissioner_config: null,
  rules: null,
  public: true,
  hidden: false,
  notes: null,
  created_at: "2026-04-09T00:00:00Z",
};

const AMONG_THEM_FRESH_LEAGUE = {
  id: "league-among-them-fresh",
  name: "Among Them Fresh",
  slug: "among-them-fresh",
  game: AMONG_THEM_GAME,
  mod: null,
  description: null,
  commissioner_key: "coworld_self_play",
  commissioner_config: null,
  rules: null,
  public: true,
  hidden: false,
  notes: null,
  created_at: "2026-04-12T00:00:00Z",
};

const GAME_OF_WEEK_RESPONSES = new Map<string, unknown>([
  ...FETCH_RESPONSES,
  ["/api/observatory/v2/games", [AMONG_THEM_GAME]],
  [
    "/api/observatory/v2/leagues",
    [AMONG_THEM_FRESH_LEAGUE, AMONG_THEM_DAILY_LEAGUE],
  ],
  [
    "/api/observatory/v2/divisions",
    [
      {
        id: "division-among-them-daily",
        name: "Daily",
        level: 1,
        description: null,
        commissioner_description: null,
        league: {
          id: AMONG_THEM_DAILY_LEAGUE.id,
          name: AMONG_THEM_DAILY_LEAGUE.name,
        },
      },
    ],
  ],
  [
    "/api/observatory/v2/divisions/division-among-them-daily/leaderboard?include_recent_rounds=200",
    [],
  ],
  [
    "/api/observatory/v2/rounds?division_id=division-among-them-daily&limit=200&offset=0",
    { entries: [], total_count: 0, limit: 200, offset: 0 },
  ],
  [
    "/api/observatory/v2/league-policy-memberships?division_id=division-among-them-daily&limit=200",
    [],
  ],
]);

const DIVISION_REPLAY_RESPONSES = new Map<string, unknown>([
  ...DIVISION_DETAIL_RESPONSES,
  [
    "/api/observatory/v2/rounds?division_id=division-1&limit=200&offset=0",
    { entries: [makeRound(7)], total_count: 1, limit: 200, offset: 0 },
  ],
  [
    "/api/observatory/v2/rounds/round-7",
    {
      ...makeRound(7),
      pools: [
        {
          id: "pool-1",
          round_id: "round-7",
          pool_index: 0,
          label: "Pool 1",
          pool_type: "episode",
          mod: null,
          env_config: null,
          coworld_id: "cow_123",
          config: {},
          status: "completed",
          error: null,
          started_at: "2026-04-09T00:00:00Z",
          completed_at: "2026-04-09T00:00:00Z",
          created_at: "2026-04-09T00:00:00Z",
        },
      ],
      results: [
        {
          id: "result-1",
          rank: 1,
          score: 0.9876,
          result_metadata: null,
          policy_version: { id: "policy-1", label: "winner:v1" },
          player: { id: "player-1", name: "Winner" },
          created_at: "2026-04-09T00:00:00Z",
        },
      ],
    },
  ],
  [
    "/api/observatory/v2/episode-requests?pool_id=pool-1&limit=1000",
    [
      {
        id: "episode-request-1",
        requester_user_id: "debug_user_id",
        pool_id: "pool-1",
        mod_id: null,
        mod_name: null,
        env_config_id: "env-coworld",
        env_config_name: "coworld_among_them_daily",
        coworld_id: "cow_123",
        seed: 42,
        assignments: [0],
        max_steps: 100,
        status: "completed",
        policy_version_ids: [],
        participants: [],
        job_id: "job-123",
        episode_id: "episode-123",
        replay_url: "s3://bucket/round-7.replay",
        scores: [],
        created_at: "2026-04-09T00:00:00Z",
      },
    ],
  ],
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
    "/api/observatory/v2/leagues",
    [
      {
        id: "league-1",
        name: "First League",
        slug: "first-league",
        game: ARENA_GAME,
        mod: null,
        description: null,
        created_at: "2026-04-09T00:00:00Z",
      },
      {
        id: "league-2",
        name: "Second League",
        slug: "second-league",
        game: ARENA_GAME,
        mod: null,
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

function expectRoundFetches(
  fetchMock: ReturnType<typeof stubFetch>,
  urls: string[],
) {
  expect(
    fetchMock.mock.calls
      .map(([input]) => String(input))
      .filter((url) => url.startsWith("/api/observatory/v2/rounds?")),
  ).toEqual(urls);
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

function RoundsDataProbe() {
  const state = useV2ExplorerData({ activeTab: "rounds", detailType: null });
  return (
    <button
      type="button"
      disabled={!state.roundsHasMore}
      onClick={() => {
        void state.loadMoreRounds();
        void state.loadMoreRounds();
      }}
    >
      {state.roundsHasMore ? "Double load" : "Loading"}
    </button>
  );
}

describe("V2Explorer", () => {
  afterEach(() => {
    cleanup();
    clearInFlightGets();
    window.location.hash = "";
    window.localStorage.clear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renders the Softmax Dashboard shell and reveals the round creation form", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch();

    const { container } = renderExplorer();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(8));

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
      "Game of the week",
      "You",
      "Leagues",
      "XP Requests",
      "Uploads",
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

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(8));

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

  it("opens the among them daily division from the game of the week shortcut", async () => {
    stubLocalStorage();
    stubFetch(GAME_OF_WEEK_RESPONSES);
    window.location.hash = "#tab=leagues&game_of_week=1";

    renderExplorer(false);

    await waitFor(() =>
      expect(
        screen.getAllByRole("heading", { name: "Among Them Daily: Daily" })
          .length,
      ).toBeGreaterThan(0),
    );
    expect(window.location.hash).toBe(
      "#tab=leagues&detail=division:division-among-them-daily",
    );
    expect(screen.queryByText("Among Them Fresh")).toBeNull();
  });

  it("shows uploads and links to a public Coworld detail view", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(COWORLD_RESPONSES);

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(8));
    fireEvent.click(screen.getByRole("button", { name: /Uploads/ }));

    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /paintarena:0.1.0/ }),
      ).toBeTruthy(),
    );
    expect(fetchMock).toHaveBeenCalledTimes(13);
    const uploadSectionHeadings = screen
      .getAllByRole("heading")
      .map((heading) => heading.textContent)
      .filter((text) =>
        ["Coworlds", "Policies", "Images"].includes(text ?? ""),
      );
    expect(uploadSectionHeadings).toEqual(["Coworlds", "Policies", "Images"]);
    expect(
      screen.getByRole("button", { name: "All" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(
      screen
        .getByRole("button", { name: "Yours" })
        .getAttribute("aria-pressed"),
    ).toBe("false");
    expect(screen.getAllByText("Paintarena Daily").length).toBeGreaterThan(0);
    expect(screen.getByText("Champion")).toBeTruthy();
    expect(screen.getByText("paintbot:v3")).toBeTruthy();
    expect(screen.queryByText("policy-version-1")).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Roles" })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Variants" })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Size" })).toBeNull();
    expect(screen.getByText("Page 1 of 2")).toBeTruthy();
    expect(screen.queryByText("extra-policy-10:v10")).toBeNull();
    expect(
      screen.getAllByText(
        "coworld upload-coworld path/to/coworld_manifest.json",
      ),
    ).toHaveLength(1);
    expect(
      screen.getByText(
        "coworld upload-policy local-policy-image:latest --name my-policy",
      ),
    ).toBeTruthy();
    expect(screen.getByText("published")).toBeTruthy();
    expect(screen.getByText("uploaded")).toBeTruthy();
    expect(
      screen.queryByText(
        "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/paintbot@sha256:grader-image",
      ),
    ).toBeNull();

    expect(
      screen.getByRole("button", { name: /paintarena:0.1.0/ }),
    ).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Page 2 of 2")).toBeTruthy();
    expect(screen.getByText("extra-policy-10:v10")).toBeTruthy();
    expect(screen.queryByText("paintbot:v3")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Yours" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(18));
    expect(
      screen
        .getByRole("button", { name: "Yours" })
        .getAttribute("aria-pressed"),
    ).toBe("true");
    expect(screen.getByText("Page 1 of 2")).toBeTruthy();
  });

  it("renders a Coworld detail inside the v2 explorer chrome", async () => {
    stubLocalStorage();
    stubFetch(
      new Map<string, unknown>([
        ...FETCH_RESPONSES,
        ["/api/observatory/v2/coworlds/cow_123", COWORLD_DETAIL_RESPONSE],
      ]),
    );
    window.location.hash = "#tab=uploads&detail=coworld:cow_123";

    renderExplorer(false);

    await waitFor(() =>
      expect(screen.getByText("Paintarena world")).toBeTruthy(),
    );
    expect(screen.queryByText("sha256:digest")).toBeNull();
    expect(screen.getByText("coworld play cow_123")).toBeTruthy();
    expect(
      screen
        .getByRole("link", { name: "https://example.com/player.md" })
        .getAttribute("href"),
    ).toBe("https://example.com/player.md");
    expect(
      screen
        .getByRole("link", { name: "https://example.com/global.md" })
        .getAttribute("href"),
    ).toBe("https://example.com/global.md");
    expect(screen.queryByText("Shape")).toBeNull();
    expect(
      screen.getAllByText("example.com/cogames/paintarena@sha256:game"),
    ).toHaveLength(1);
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

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(10));
    await waitFor(() =>
      expect(repo.queryEpisodes).toHaveBeenCalledWith({
        episode_ids: ["episode-123"],
        limit: 1,
        offset: 0,
      }),
    );
    expect(fetchMock).toHaveBeenCalledTimes(10);
    expect(
      screen.getByRole("link", { name: "Open Viewer" }).getAttribute("href"),
    ).toBe(
      `/observatory/coworld-replays/${encodeURIComponent("cow_123")}?replay_uri=${encodeURIComponent("https://replays.example.com/replay.json.z")}`,
    );
    expect(screen.getByRole("link", { name: "Download Replay" })).toBeTruthy();
    expect(screen.queryByTitle("Coworld replay")).toBeNull();
    expect(
      screen.getByText(
        "uv run coworld replay cow_123 https://replays.example.com/replay.json.z",
      ),
    ).toBeTruthy();
  });

  it("renders Coworld episode requests without mod fields", async () => {
    stubLocalStorage();
    stubFetch(COWORLD_EPISODE_RESPONSES);
    window.location.hash = "#tab=episode-requests";

    renderExplorer();

    expect(
      await screen.findByRole("columnheader", { name: "Experience" }),
    ).toBeTruthy();
    expect(
      screen.getAllByText("coworld_paintarena_default").length,
    ).toBeGreaterThan(0);

    const [experienceFilter] = screen.getAllByRole("combobox");
    expect(
      within(experienceFilter).getByRole("option", {
        name: "coworld_paintarena_default",
      }),
    ).toBeTruthy();

    fireEvent.change(
      screen.getByPlaceholderText("Search policy, experience, or seed..."),
      { target: { value: "paintarena" } },
    );
    expect(
      screen.getAllByText("coworld_paintarena_default").length,
    ).toBeGreaterThan(0);
  });

  it("orders leagues newest first on the leagues tab", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(LEAGUES_ORDER_RESPONSES);
    window.location.hash = "#tab=leagues";

    const { container } = renderExplorer();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(7));
    await screen.findByText("Zulu League");

    const leagueCards = Array.from(
      container.querySelectorAll("article[role='button']"),
    );
    expect(
      leagueCards.map((card) => card.querySelector("button")?.textContent),
    ).toEqual(["Zulu League", "Middle League", "Aardvark League"]);
  });

  it("does not show You tab league submission actions", async () => {
    stubLocalStorage();
    stubFetch(YOU_AVAILABLE_LEAGUES_RESPONSES);

    renderExplorer(false);

    await screen.findByText("Join a league to start tracking standings.");
    fireEvent.click(screen.getByRole("button", { name: "Browse leagues" }));
    await waitFor(() => expect(window.location.hash).toBe("#tab=leagues"));
    expect(screen.queryByText("Available leagues")).toBeNull();
    expect(screen.queryByText(/Nominate/i)).toBeNull();
  });

  it("fetches older round pages after revealing the loaded Rounds page", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(MANY_ROUNDS_RESPONSES);
    window.location.hash = "#tab=rounds";

    renderExplorer();

    await screen.findByText("#50");
    expect(screen.queryByText("#51")).toBeNull();
    expectRoundFetches(fetchMock, ["/api/observatory/v2/rounds?limit=200"]);

    fireEvent.click(screen.getByRole("button", { name: /Load more rounds/ }));

    expect(screen.getByText("#51")).toBeTruthy();
    expectRoundFetches(fetchMock, ["/api/observatory/v2/rounds?limit=200"]);

    fireEvent.click(screen.getByRole("button", { name: /Load more rounds/ }));
    fireEvent.click(screen.getByRole("button", { name: /Load more rounds/ }));
    fireEvent.click(screen.getByRole("button", { name: /Load more rounds/ }));

    await screen.findByText("#201");
    expectRoundFetches(fetchMock, [
      "/api/observatory/v2/rounds?limit=200",
      "/api/observatory/v2/rounds?limit=200&offset=200",
    ]);
  });

  it("does not issue overlapping older round page requests", async () => {
    const fetchMock = stubFetch(MANY_ROUNDS_RESPONSES);

    render(<RoundsDataProbe />);

    const loadButton = await screen.findByRole("button", {
      name: "Double load",
    });
    fireEvent.click(loadButton);

    await waitFor(() => {
      expectRoundFetches(fetchMock, [
        "/api/observatory/v2/rounds?limit=200",
        "/api/observatory/v2/rounds?limit=200&offset=200",
      ]);
    });
  });

  it("fetches only one older page per filtered Load More click", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(FILTERED_ROUNDS_RESPONSES);
    window.location.hash = "#tab=rounds";

    renderExplorer();

    await screen.findByText("#50");
    fireEvent.click(screen.getByRole("button", { name: "Failed" }));
    expect(screen.queryByText("#401")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /Load more rounds/ }));

    await waitFor(() =>
      expectRoundFetches(fetchMock, [
        "/api/observatory/v2/rounds?limit=200",
        "/api/observatory/v2/rounds?limit=200&offset=200",
      ]),
    );
    expect(screen.queryByText("#401")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /Load more rounds/ }));

    await screen.findByText("#401");
    expect(screen.queryByText("#201")).toBeNull();
    expectRoundFetches(fetchMock, [
      "/api/observatory/v2/rounds?limit=200",
      "/api/observatory/v2/rounds?limit=200&offset=200",
      "/api/observatory/v2/rounds?limit=200&offset=400",
    ]);
  });

  it("ignores stale game detail hashes", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(GAME_DETAIL_SUBMIT_RESPONSES);
    window.location.hash = "#tab=leagues&detail=game:game-1";

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(7));
    expect(screen.queryByRole("button", { name: "Games" })).toBeNull();
    expect(screen.queryByText("Submit to League")).toBeNull();
    expect(screen.getByText("First League")).toBeTruthy();
    expect(screen.getByText("Second League")).toBeTruthy();
  });

  it("keeps external users out of admin hash tabs", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch();

    renderExplorer(false);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(8));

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

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(8));

    window.location.hash = "#tab=leagues&detail=division:division-1";
    window.dispatchEvent(new HashChangeEvent("hashchange"));

    await waitFor(() =>
      expect(screen.getAllByText("Bronze").length).toBeGreaterThan(0),
    );
    expect(
      screen.getByRole("heading", { name: "Public League: Bronze" }),
    ).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Details" })).toBeNull();
    await waitFor(() =>
      expect(screen.getAllByText("Submit to League").length).toBeGreaterThan(0),
    );
    expect(screen.getByText("Browse")).toBeTruthy();
  });

  it("shows replay status without a round-level replay shortcut", async () => {
    stubLocalStorage();
    stubFetch(DIVISION_REPLAY_RESPONSES);

    renderExplorer(false);

    window.location.hash = "#tab=leagues&detail=division:division-1";
    window.dispatchEvent(new HashChangeEvent("hashchange"));

    await screen.findByText("1 replay-ready / 1 total");
    expect(screen.queryByRole("link", { name: "Watch replay" })).toBeNull();
    expect(screen.getByText("Winner")).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Replay" }).getAttribute("href"),
    ).toBe(
      "/observatory/coworld-replays/cow_123?replay_uri=s3%3A%2F%2Fbucket%2Fround-7.replay",
    );
  });

  it("shows the full league detail breadcrumb trail", async () => {
    stubLocalStorage();
    stubFetch(LEAGUE_DETAIL_RESPONSES);
    window.location.hash = "#tab=leagues&detail=league:league-1";

    const { container } = renderExplorer(false);

    await waitFor(() =>
      expect(
        screen.getAllByRole("heading", { name: "Public League" }).length,
      ).toBeGreaterThan(0),
    );

    const breadcrumbs = container.querySelector("main nav");
    if (!(breadcrumbs instanceof HTMLElement)) {
      throw new Error("Expected league detail breadcrumbs.");
    }
    expect(
      within(breadcrumbs)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["Leagues"]);
    expect(within(breadcrumbs).getByText("Public League")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Details" })).toBeNull();
    expect(screen.queryByText("Game")).toBeNull();
    expect(screen.queryByText("Created")).toBeNull();
    expect(screen.getAllByText("arena-prime").length).toBeGreaterThan(0);
    expect(screen.queryByText("Nominate champion")).toBeNull();
  });

  it("copies a Coworld league play prompt from league detail", async () => {
    stubLocalStorage();
    stubFetch(CANONICAL_LEAGUE_DETAIL_RESPONSES);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    window.location.hash = "#tab=leagues&detail=league:league-1";

    renderExplorer(false);

    const copyButton = await screen.findByRole("button", {
      name: "Copy play prompt",
    });
    const promptPreview = screen.getByText((_, element) =>
      Boolean(
        element?.tagName === "PRE" &&
        element.textContent?.startsWith(
          "# Softmax League Participation Prompt",
        ),
      ),
    );
    expect(promptPreview.textContent).toContain(
      "uv run coworld download arena-prime --output-dir ./coworld",
    );
    expect(promptPreview.textContent).toContain(
      "uv run python -m json.tool ./coworld/coworld_manifest.json",
    );
    expect(promptPreview.textContent).toContain(
      "uv run coworld play ./coworld/coworld_manifest.json",
    );
    expect(promptPreview.textContent).toContain(
      "packages/coworld/src/coworld/COWORLD_README.md",
    );

    fireEvent.click(copyButton);

    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        expect.stringContaining("uv run coworld submit --help"),
      ),
    );
    expect(writeText).toHaveBeenCalledWith(
      expect.stringContaining("Submit to league `league-1`"),
    );
    expect(writeText).toHaveBeenCalledWith(
      expect.stringContaining("game.docs.pages"),
    );
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("play.md"));
  });

  it("opens the canonical Coworld from league detail", async () => {
    stubLocalStorage();
    const fetchMock = stubFetch(
      new Map<string, unknown>([
        ...CANONICAL_LEAGUE_DETAIL_RESPONSES,
        [
          "/api/observatory/v2/coworlds/cow_canonical",
          CANONICAL_COWORLD_DETAIL_RESPONSE,
        ],
      ]),
    );
    window.location.hash = "#tab=leagues&detail=league:league-1";

    renderExplorer(false);

    const viewCoworld = await screen.findByRole("button", {
      name: /View coworld/,
    });
    fireEvent.click(viewCoworld);

    await screen.findByText("coworld play cow_canonical");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/observatory/v2/coworlds/cow_canonical",
      { cache: "no-store" },
    );
  });
});
