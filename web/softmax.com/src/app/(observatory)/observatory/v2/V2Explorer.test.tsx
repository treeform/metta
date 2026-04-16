// @vitest-environment jsdom

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { V2Explorer } from "./V2Explorer";

const FETCH_RESPONSES = new Map<string, unknown>([
  ["/api/observatory/v2/schema?include_counts=true", { tables: [] }],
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
  ["/api/observatory/v2/rounds", []],
  ["/api/observatory/v2/pools", []],
  ["/api/observatory/v2/episode-requests", []],
]);

describe("V2Explorer", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("opts the shell and native selects into the warm v2 chrome", async () => {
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

    const { container } = render(<V2Explorer />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(13));

    const shell = container.firstElementChild;
    if (!(shell instanceof HTMLElement)) {
      throw new Error("Expected the v2 shell root element.");
    }
    expect(shell.style.colorScheme).toBe("light");

    fireEvent.click(screen.getByRole("button", { name: /Rounds/ }));
    fireEvent.click(screen.getByTitle("Create Round"));

    await waitFor(() =>
      expect(screen.getAllByRole("combobox").length).toBeGreaterThan(0),
    );
    const className =
      screen.getAllByRole("combobox")[0]?.getAttribute("class") ?? "";

    expect(className).toContain("appearance-none");
    expect(className).toContain("[color-scheme:light]");
    expect(className).toContain("[background-image:url");
  });
});
