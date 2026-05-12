// @vitest-environment jsdom

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const notFound = vi.fn();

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

vi.mock("@observatory/components/layouts/StandardPageLayout", () => ({
  StandardPageLayout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}));

describe("/observatory/coworld-replays/[coworldId]", () => {
  afterEach(() => {
    cleanup();
    vi.resetAllMocks();
  });

  it("starts the live Coworld replay frame for Among Them replay artifacts", async () => {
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

    const frame = screen.getByTestId("coworld-replay-frame");
    expect(frame).toBeTruthy();
    expect(
      within(frame).getByText("cow_153c60d7-2b95-4327-b43a-65101ebc4e17"),
    ).toBeTruthy();
    expect(within(frame).getByText(replayUri)).toBeTruthy();
    expect(notFound).not.toHaveBeenCalled();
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
    expect(screen.queryByTestId("coworld-replay-frame")).toBeNull();
  });
});
