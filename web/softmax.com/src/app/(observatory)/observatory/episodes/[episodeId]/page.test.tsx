// @vitest-environment jsdom

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const getRepo = vi.fn();
const notFound = vi.fn();

vi.mock("next/navigation", () => ({
  notFound,
}));

vi.mock("@observatory/lib/repo/server", () => ({
  getRepo,
}));

vi.mock("@observatory/components/Card", () => ({
  Card: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <section>
      <h2>{title}</h2>
      {children}
    </section>
  ),
}));

vi.mock("@observatory/components/layouts/StandardPageLayout", () => ({
  StandardPageLayout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}));

vi.mock("@observatory/components/ReplayViewer", () => ({
  ReplayViewer: ({ replayUrl }: { replayUrl: string | null }) => (
    <div>{replayUrl}</div>
  ),
}));

vi.mock("@observatory/components/SmallHeader", () => ({
  SmallHeader: ({ children }: { children: React.ReactNode }) => (
    <h3>{children}</h3>
  ),
}));

vi.mock("@observatory/components/TagList", () => ({
  TagList: ({ tags }: { tags: Record<string, string> }) => (
    <div>{Object.keys(tags).join(",")}</div>
  ),
}));

vi.mock("@observatory/lib/debug/ServerDebugDrain", () => ({
  ServerDebugDrain: () => null,
}));

vi.mock("../../episode-jobs/JobsTable", () => ({
  JobsTable: () => <div data-testid="jobs-table">Jobs table</div>,
}));

vi.mock("./PoliciesAndAgents", () => ({
  GameStats: () => <div data-testid="game-stats">Game stats</div>,
  PoliciesAndAgents: ({ jobId }: { jobId?: string }) => (
    <div data-testid="policies-and-agents">{jobId ?? "no job"}</div>
  ),
}));

function buildRepo(isSoftmaxTeamMember: boolean) {
  return {
    queryEpisodes: vi.fn().mockResolvedValue({
      episodes: [
        {
          id: "264adc64-5265-435b-b54f-ea4777769e70",
          replay_url: "https://example.com/replay",
          thumbnail_url: null,
          attributes: { stats: { game: { score: 1 } } },
          eval_task_id: null,
          created_at: "2026-04-10T12:00:00Z",
          tags: { job_id: "job_123" },
          avg_rewards: {},
          job_id: "job_123",
        },
      ],
    }),
    whoami: vi.fn().mockResolvedValue({
      is_softmax_team_member: isSoftmaxTeamMember,
    }),
    getJobs: vi.fn().mockResolvedValue([{ id: "job_123" }]),
  };
}

describe("/observatory/episodes/[episodeId]", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("does not fetch or render team-only job data for external users", async () => {
    const repo = buildRepo(false);
    getRepo.mockResolvedValue(repo);

    const { default: EpisodeDetailPage } = await import("./page");

    render(
      await EpisodeDetailPage({
        params: Promise.resolve({
          episodeId: "264adc64-5265-435b-b54f-ea4777769e70",
        }),
      } as PageProps<"/observatory/episodes/[episodeId]">),
    );

    expect(repo.getJobs).not.toHaveBeenCalled();
    expect(screen.queryByTestId("jobs-table")).toBeNull();
    expect(screen.queryByTestId("policies-and-agents")).toBeNull();
    expect(screen.queryByText(/Job: job_123/i)).toBeNull();
  });

  it("fetches and renders job data for softmax team members", async () => {
    const repo = buildRepo(true);
    getRepo.mockResolvedValue(repo);

    const { default: EpisodeDetailPage } = await import("./page");

    render(
      await EpisodeDetailPage({
        params: Promise.resolve({
          episodeId: "264adc64-5265-435b-b54f-ea4777769e70",
        }),
      } as PageProps<"/observatory/episodes/[episodeId]">),
    );

    expect(repo.getJobs).toHaveBeenCalledWith({
      job_id: "job_123",
      limit: 1,
    });
    expect(screen.getByTestId("jobs-table")).toBeTruthy();
    expect(screen.getByTestId("policies-and-agents")).toBeTruthy();
    expect(screen.getByText(/Job: job_123/i)).toBeTruthy();
  });
});
