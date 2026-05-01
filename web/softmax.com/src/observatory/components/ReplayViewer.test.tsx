// @vitest-environment jsdom

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  ReplayViewer,
  bitWorldReplayViewerUrl,
  normalizeReplayUrl,
} from "./ReplayViewer";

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
});
