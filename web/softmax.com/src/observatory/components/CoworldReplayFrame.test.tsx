// @vitest-environment jsdom

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CoworldReplayFrame } from "./CoworldReplayFrame";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("CoworldReplayFrame", () => {
  it("starts a Coworld replay session and embeds the returned viewer URL", async () => {
    const viewerUrl = "https://viewer.example.com/replay";
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ viewer_url: viewerUrl }),
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <CoworldReplayFrame
        coworldId="cow_test123"
        replayUri="https://storage.example.com/replays/game1.json.gz"
      />,
    );

    expect(screen.getByText("Starting replay...")).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByTitle("Coworld replay").getAttribute("src")).toBe(
        viewerUrl,
      );
    });
    expect(screen.getByText("Loading replay...")).toBeTruthy();
    expect(screen.getByTitle("Coworld replay").getAttribute("sandbox")).toBe(
      "allow-scripts allow-same-origin",
    );
    fireEvent.load(screen.getByTitle("Coworld replay"));
    await waitFor(() => {
      expect(screen.queryByText("Loading replay...")).toBeNull();
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/observatory/v2/coworlds/replays/session",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          coworld_id: "cow_test123",
          replay_uri: "https://storage.example.com/replays/game1.json.gz",
        }),
      },
    );
  });
});
