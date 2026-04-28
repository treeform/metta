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

function stubFetch() {
  const fetchMock = vi.fn((input: string | URL | Request) => {
    const url = typeof input === "string" ? input : input.toString();
    const body = FETCH_RESPONSES.get(url);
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

function renderExplorer(isSoftmaxTeamMember = true) {
  return render(
    <AppContext.Provider
      value={{
        repo: {} as never,
        apiBaseUrl: "https://api.example.com",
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

  it("renders the Softmax Universe shell and reveals the round creation form", async () => {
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
});
