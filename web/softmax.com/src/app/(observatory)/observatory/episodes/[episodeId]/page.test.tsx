// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobRequest } from "@observatory/lib/repo";

const getRepo = vi.fn();
const getObservatoryViewer = vi.fn();
const notFound = vi.fn();

vi.mock("next/navigation", () => ({
  notFound,
}));

vi.mock("@observatory/lib/repo/server", () => ({
  getRepo,
  getObservatoryViewer,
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
  ReplayViewer: ({
    replayUrl,
    viewer,
    downloadUrl,
  }: {
    replayUrl: string | null;
    viewer?: "mettascope" | "bitworld";
    downloadUrl?: string | null;
  }) => (
    <div>
      <span>{replayUrl}</span>
      <span data-testid="replay-viewer">{viewer ?? "mettascope"}</span>
      <span data-testid="replay-download">{downloadUrl ?? ""}</span>
    </div>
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

function buildRepo(
  gameEngine = "mettagrid",
  episodeTags: Record<string, string> = { job_id: "job_123" },
  jobType: JobRequest["job_type"] = "episode",
) {
  const jobRequest: JobRequest = {
    id: "job_123",
    job_type: jobType,
    status: "completed",
    user_id: "user_123",
    user: null,
    created_at: "2026-04-10T12:00:00Z",
    dispatched_at: "2026-04-10T12:00:01Z",
    running_at: "2026-04-10T12:00:02Z",
    completed_at: "2026-04-10T12:00:03Z",
    worker: "episode-worker",
    job: { game_engine: gameEngine },
    idempotency_key: null,
    result: null,
    error: null,
    error_type: null,
    policy_versions: [],
  };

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
          tags: episodeTags,
          avg_rewards: {},
          job_id: "job_123",
        },
      ],
    }),
    getJobs: vi.fn().mockResolvedValue([jobRequest]),
  };
}

describe("/observatory/episodes/[episodeId]", () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("does not fetch or render team-only job data for external users", async () => {
    const repo = buildRepo();
    getRepo.mockResolvedValue(repo);
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: false,
    });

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
    expect(screen.getByTestId("replay-viewer").textContent).toBe("mettascope");
    expect(screen.getByTestId("replay-download").textContent).toBe(
      "/api/observatory/jobs/job_123/artifacts/replay",
    );
  });

  it("uses public replay URLs for external BitWorld episodes", async () => {
    const repo = buildRepo("mettagrid", {
      job_id: "job_123",
      game: "bitworld_among_them_8p",
    });
    getRepo.mockResolvedValue(repo);
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: false,
    });

    const { default: EpisodeDetailPage } = await import("./page");

    render(
      await EpisodeDetailPage({
        params: Promise.resolve({
          episodeId: "264adc64-5265-435b-b54f-ea4777769e70",
        }),
      } as PageProps<"/observatory/episodes/[episodeId]">),
    );

    expect(repo.getJobs).not.toHaveBeenCalled();
    expect(screen.getByTestId("replay-viewer").textContent).toBe("bitworld");
    expect(screen.getByTestId("replay-download").textContent).toBe(
      "/api/observatory/jobs/job_123/artifacts/replay",
    );
  });

  it("keeps external CogsGuard episodes on MettaScope", async () => {
    const repo = buildRepo("mettagrid", {
      job_id: "job_123",
      game: "cogsguard",
    });
    getRepo.mockResolvedValue(repo);
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: false,
    });

    const { default: EpisodeDetailPage } = await import("./page");

    render(
      await EpisodeDetailPage({
        params: Promise.resolve({
          episodeId: "264adc64-5265-435b-b54f-ea4777769e70",
        }),
      } as PageProps<"/observatory/episodes/[episodeId]">),
    );

    expect(repo.getJobs).not.toHaveBeenCalled();
    expect(screen.getByTestId("replay-viewer").textContent).toBe("mettascope");
    expect(screen.getByTestId("replay-download").textContent).toBe(
      "/api/observatory/jobs/job_123/artifacts/replay",
    );
  });

  it("fetches and renders job data for softmax team members", async () => {
    const repo = buildRepo();
    getRepo.mockResolvedValue(repo);
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: true,
    });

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
    expect(screen.getByTestId("replay-viewer").textContent).toBe("mettascope");
    expect(screen.getByTestId("replay-download").textContent).toBe(
      "/api/observatory/jobs/job_123/artifacts/replay",
    );
  });

  it("uses the BitWorld viewer and provides download for BitWorld episode jobs", async () => {
    const repo = buildRepo("bitworld");
    getRepo.mockResolvedValue(repo);
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: true,
    });

    const { default: EpisodeDetailPage } = await import("./page");

    render(
      await EpisodeDetailPage({
        params: Promise.resolve({
          episodeId: "264adc64-5265-435b-b54f-ea4777769e70",
        }),
      } as PageProps<"/observatory/episodes/[episodeId]">),
    );

    expect(screen.getByTestId("replay-viewer").textContent).toBe("bitworld");
    expect(screen.getByTestId("replay-download").textContent).toBe(
      "/api/observatory/jobs/job_123/artifacts/replay",
    );
  });

  it("links to coworld replay page for Coworld episode jobs", async () => {
    const repo = buildRepo(
      "mettagrid",
      { job_id: "job_123", coworld_id: "cow_test" },
      "coworld_episode",
    );
    getRepo.mockResolvedValue(repo);
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: true,
    });

    const { default: EpisodeDetailPage } = await import("./page");

    render(
      await EpisodeDetailPage({
        params: Promise.resolve({
          episodeId: "264adc64-5265-435b-b54f-ea4777769e70",
        }),
      } as PageProps<"/observatory/episodes/[episodeId]">),
    );

    expect(screen.queryByTestId("replay-viewer")).toBeNull();
    const replayLink = screen.getByRole("link", {
      name: "View Coworld Replay",
    });
    expect(replayLink.getAttribute("href")).toContain("cow_test");
    expect(replayLink.getAttribute("href")).toContain("replay_uri=");
    expect(screen.getByRole("link", { name: "Download Replay" })).toBeTruthy();
  });
});
