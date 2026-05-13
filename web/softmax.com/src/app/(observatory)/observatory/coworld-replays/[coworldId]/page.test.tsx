// @vitest-environment jsdom

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const notFound = vi.fn();
const getApiHeadersFromSession = vi.fn(async () => ({
  Authorization: "Bearer token",
}));

vi.mock("@/observatory/api-base-url", () => ({
  getObservatoryApiBaseUrl: () => "https://api.example.com/",
}));

vi.mock("@/observatory/auth/server", () => ({
  getApiHeadersFromSession,
}));

vi.mock("next/navigation", () => ({
  notFound,
}));

vi.mock("@observatory/components/Card", () => ({
  Card: ({ children }: { children: React.ReactNode }) => (
    <section>{children}</section>
  ),
}));

vi.mock("@observatory/components/CoworldReplayFrame", () => ({
  CoworldReplayFrame: ({
    coworldId,
    replayUri,
  }: {
    coworldId: string;
    replayUri: string;
  }) => (
    <div data-testid="coworld-replay-frame">
      <span>{coworldId}</span>
      <span>{replayUri}</span>
    </div>
  ),
}));

vi.mock("@observatory/components/ReplayViewer", () => ({
  ReplayViewer: ({
    replayUrl,
    viewer,
  }: {
    replayUrl: string;
    viewer: string;
  }) => (
    <div data-testid="replay-viewer">
      <span>{viewer}</span>
      <span>{replayUrl}</span>
    </div>
  ),
}));

vi.mock("@observatory/components/layouts/StandardPageLayout", () => ({
  StandardPageLayout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}));

describe("/observatory/coworld-replays/[coworldId]", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({
          id: "cow_153c60d7-2b95-4327-b43a-65101ebc4e17",
          name: "among_them",
          version: "0.1.8",
          manifest: { game: { name: "among_them" } },
          manifest_hash: "abc",
          size_bytes: 1,
          canonical: true,
        }),
      })),
    );
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it("opens Among Them Coworld replays in the BitWorld replay viewer", async () => {
    const { default: CoworldReplayPage } = await import("./page");
    const replayUri =
      "https://softmax-public.s3.amazonaws.com/replays/48f393c6-b488-41f5-85c8-4771b902f486.json.z";

    render(
      await CoworldReplayPage({
        params: Promise.resolve({
          coworldId: "cow_153c60d7-2b95-4327-b43a-65101ebc4e17",
        }),
        searchParams: Promise.resolve({ replay_uri: replayUri }),
      } as PageProps<"/observatory/coworld-replays/[coworldId]">),
    );

    expect(fetch).toHaveBeenCalledWith(
      "https://api.example.com/v2/coworlds/cow_153c60d7-2b95-4327-b43a-65101ebc4e17",
      {
        headers: { Authorization: "Bearer token" },
        cache: "no-store",
      },
    );
    const frame = screen.getByTestId("replay-viewer");
    expect(frame).toBeTruthy();
    expect(within(frame).getByText("bitworld")).toBeTruthy();
    expect(within(frame).getByText(replayUri)).toBeTruthy();
    expect(screen.queryByTestId("coworld-replay-frame")).toBeNull();
    expect(notFound).not.toHaveBeenCalled();
  });

  it("keeps non-BitWorld Coworld replays on the Coworld replay frame", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        id: "cow_paint",
        name: "paintarena",
        version: "0.1.0",
        manifest: { game: { name: "paintarena" } },
        manifest_hash: "abc",
        size_bytes: 1,
        canonical: true,
      }),
    } as Response);
    const { default: CoworldReplayPage } = await import("./page");
    const replayUri = "https://storage.example.com/replay.json.z";

    render(
      await CoworldReplayPage({
        params: Promise.resolve({ coworldId: "cow_paint" }),
        searchParams: Promise.resolve({ replay_uri: replayUri }),
      } as PageProps<"/observatory/coworld-replays/[coworldId]">),
    );

    const frame = screen.getByTestId("coworld-replay-frame");
    expect(within(frame).getByText("cow_paint")).toBeTruthy();
    expect(within(frame).getByText(replayUri)).toBeTruthy();
    expect(screen.queryByTestId("replay-viewer")).toBeNull();
  });

  it("falls back to the Coworld replay frame when Coworld lookup fails", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: false,
      status: 404,
      text: async () => "not found",
    } as Response);
    const { default: CoworldReplayPage } = await import("./page");
    const replayUri = "https://storage.example.com/replay.json.z";

    render(
      await CoworldReplayPage({
        params: Promise.resolve({ coworldId: "cow_missing" }),
        searchParams: Promise.resolve({ replay_uri: replayUri }),
      } as PageProps<"/observatory/coworld-replays/[coworldId]">),
    );

    const frame = screen.getByTestId("coworld-replay-frame");
    expect(within(frame).getByText("cow_missing")).toBeTruthy();
    expect(within(frame).getByText(replayUri)).toBeTruthy();
    expect(screen.queryByTestId("replay-viewer")).toBeNull();
  });

  it("shows a missing replay message without starting a replay session", async () => {
    const { default: CoworldReplayPage } = await import("./page");

    render(
      await CoworldReplayPage({
        params: Promise.resolve({
          coworldId: "cow_153c60d7-2b95-4327-b43a-65101ebc4e17",
        }),
        searchParams: Promise.resolve({}),
      } as PageProps<"/observatory/coworld-replays/[coworldId]">),
    );

    expect(
      screen.getByText("Replay not available — missing replay_uri parameter."),
    ).toBeTruthy();
    expect(fetch).not.toHaveBeenCalled();
    expect(screen.queryByTestId("coworld-replay-frame")).toBeNull();
  });
});
