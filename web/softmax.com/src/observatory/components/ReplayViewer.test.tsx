// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ReplayViewer,
  bitWorldReplayViewerUrl,
  normalizeReplayUrl,
} from "./ReplayViewer";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("normalizeReplayUrl", () => {
  it("keeps existing CogsGuard replays on MettaScope", () => {
    const replayUrl =
      "https://softmax-public.s3.us-east-1.amazonaws.com/cogsguard/replays/job.json";

    expect(normalizeReplayUrl(replayUrl)).toBe(
      `https://metta-ai.github.io/metta/mettascope/mettascope.html?replay=${replayUrl}`,
    );
  });
});

describe("bitWorldReplayViewerUrl", () => {
  it("builds the hosted Among Them viewer URL for public BitWorld replays", () => {
    const replayUrl =
      "https://softmax-public.s3.amazonaws.com/bitworld/among_them/replays/job.rep";
    const viewerUrl = bitWorldReplayViewerUrl(replayUrl);

    expect(viewerUrl).toBe(
      "https://softmax-public.s3.us-east-1.amazonaws.com/bitworld/among_them/1/replay_viewer.html?replay=https%3A%2F%2Fsoftmax-public.s3.us-east-1.amazonaws.com%2Fbitworld%2Famong_them%2Freplays%2Fjob.rep",
    );
  });

  it("converts generic public replay objects to the BitWorld replay artifact URL", () => {
    const replayUrl =
      "https://softmax-public.s3.amazonaws.com/replays/job.json.z";
    const viewerUrl = bitWorldReplayViewerUrl(replayUrl);

    expect(viewerUrl).toBe(
      "https://softmax-public.s3.us-east-1.amazonaws.com/bitworld/among_them/1/replay_viewer.html?replay=https%3A%2F%2Fsoftmax-public.s3.us-east-1.amazonaws.com%2Fbitworld%2Famong_them%2Freplays%2Fjob.rep",
    );
  });
});

describe("ReplayViewer", () => {
  it("embeds the BitWorld viewer while keeping the raw replay download", () => {
    const replayUrl =
      "https://softmax-public.s3.amazonaws.com/bitworld/among_them/replays/job.rep";

    render(<ReplayViewer replayUrl={replayUrl} viewer="bitworld" />);

    expect(screen.getByTitle("Episode replay").getAttribute("src")).toBe(
      bitWorldReplayViewerUrl(replayUrl),
    );
    expect(
      screen
        .getByRole("link", { name: "Download Replay" })
        .getAttribute("href"),
    ).toBe(replayUrl);
  });

  it("links Coworld replays to the trusted replay page", () => {
    const replayUrl = "s3://softmax-public/replays/job.json.z";

    render(
      <ReplayViewer
        replayUrl={replayUrl}
        viewer="coworld"
        coworldId="cow_11111111-1111-1111-1111-111111111111"
        downloadUrl="/api/observatory/jobs/11111111-1111-1111-1111-111111111111/artifacts/replay"
      />,
    );

    expect(
      screen.getByRole("link", { name: "Open Viewer" }).getAttribute("href"),
    ).toBe(
      `/observatory/coworld-replays/${encodeURIComponent("cow_11111111-1111-1111-1111-111111111111")}?replay_uri=${encodeURIComponent(replayUrl)}`,
    );
    expect(
      screen.getByText(
        "uv run coworld replay cow_11111111-1111-1111-1111-111111111111 s3://softmax-public/replays/job.json.z",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Copy Url" })).toBeNull();
    expect(screen.queryByTitle("Episode replay")).toBeNull();
  });
});
