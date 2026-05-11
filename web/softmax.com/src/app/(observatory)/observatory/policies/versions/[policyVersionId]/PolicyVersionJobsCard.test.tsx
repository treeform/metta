// @vitest-environment jsdom

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const getRepo = vi.fn();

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

vi.mock("@observatory/components/PaginatedControls", () => ({
  PaginatedControls: () => <div data-testid="pagination" />,
}));

vi.mock("@observatory/components/RefreshButton", () => ({
  RefreshButton: () => <button>Refresh</button>,
}));

vi.mock("@observatory/components/SearchParamInput", () => ({
  SearchParamInput: ({ placeholder }: { placeholder: string }) => (
    <input placeholder={placeholder} />
  ),
}));

vi.mock("@observatory/lib/debug/ServerDebugDrain", () => ({
  ServerDebugDrain: () => null,
}));

vi.mock("../../../episode-jobs/JobFilters", () => ({
  JobFilters: () => <div data-testid="job-filters" />,
}));

vi.mock("../../../episode-jobs/JobsTable", () => ({
  JobsTable: () => <table data-testid="jobs-table" />,
}));

describe("PolicyVersionJobsCard", () => {
  const getJobs = vi.fn();
  const getSeasons = vi.fn();

  beforeEach(() => {
    vi.resetAllMocks();
    getJobs.mockResolvedValue([]);
    getSeasons.mockResolvedValue([]);
    getRepo.mockResolvedValue({
      getJobs,
      getSeasons,
    });
  });

  it("does not restrict policy version jobs to classic episode jobs", async () => {
    const { PolicyVersionJobsCard } = await import("./PolicyVersionJobsCard");

    render(
      await PolicyVersionJobsCard({
        policyVersionId: "1b6a2501-c889-47ef-911a-99bcb7097adc",
        searchParams: Promise.resolve({}),
      }),
    );

    expect(screen.getByText("No jobs found")).toBeTruthy();
    expect(getJobs).toHaveBeenCalledWith(
      expect.objectContaining({
        policy_version_id: "1b6a2501-c889-47ef-911a-99bcb7097adc",
        limit: 50,
        offset: 0,
      }),
    );
    expect(getJobs.mock.calls[0][0]).not.toHaveProperty("job_type");
  });
});
