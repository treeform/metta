// @vitest-environment jsdom

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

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

vi.mock("@observatory/components/CopyableUri", () => ({
  CopyableUri: ({ uri }: { uri: string }) => <div>{uri}</div>,
}));

vi.mock("@observatory/components/LinkButton", () => ({
  LinkButton: ({
    href,
    children,
  }: {
    href: string;
    children: React.ReactNode;
  }) => <a href={href}>{children}</a>,
}));

vi.mock("@observatory/components/Spinner", () => ({
  Spinner: () => <div>Spinner</div>,
}));

vi.mock("@observatory/components/UserDisplay", () => ({
  UserDisplay: ({ userId }: { userId: string }) => <span>{userId}</span>,
}));

vi.mock("@observatory/lib/debug/ServerDebugDrain", () => ({
  ServerDebugDrain: () => null,
}));

vi.mock("./PolicyVersionAssayCard", () => ({
  PolicyVersionAssayCard: () => <div data-testid="assay-card">Assay</div>,
}));

vi.mock("./PolicyVersionJobsCard", () => ({
  PolicyVersionJobsCard: () => <div data-testid="jobs-card">Jobs</div>,
}));

vi.mock("./PolicyVersionTournamentMembershipsCard", () => ({
  PolicyVersionTournamentMembershipsCard: () => (
    <div data-testid="membership-card">Memberships</div>
  ),
}));

describe("/observatory/policies/versions/[policyVersionId]", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    getRepo.mockResolvedValue({
      getPolicyVersion: vi.fn().mockResolvedValue({
        id: "pv_123",
        name: "test-policy",
        version: 7,
        created_at: "2026-04-10T12:00:00Z",
        user_id: "user_123",
        user: null,
      }),
    });
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: false,
    });
  });

  it("does not render team-only controls for external users", async () => {
    const { default: PolicyVersionPage } = await import("./page");

    render(
      await PolicyVersionPage({
        params: Promise.resolve({ policyVersionId: "pv_123" }),
        searchParams: Promise.resolve({}),
      } as PageProps<"/observatory/policies/versions/[policyVersionId]">),
    );

    expect(screen.queryByText("View Profile")).toBeNull();
    expect(screen.queryByTestId("jobs-card")).toBeNull();
    expect(screen.getByTestId("membership-card")).toBeTruthy();
    expect(screen.getByTestId("assay-card")).toBeTruthy();
  });

  it("renders team-only controls for softmax team members", async () => {
    getRepo.mockResolvedValue({
      getPolicyVersion: vi.fn().mockResolvedValue({
        id: "pv_123",
        name: "test-policy",
        version: 7,
        created_at: "2026-04-10T12:00:00Z",
        user_id: "user_123",
        user: null,
      }),
    });
    getObservatoryViewer.mockResolvedValue({
      is_softmax_team_member: true,
    });
    const { default: PolicyVersionPage } = await import("./page");

    render(
      await PolicyVersionPage({
        params: Promise.resolve({ policyVersionId: "pv_123" }),
        searchParams: Promise.resolve({}),
      } as PageProps<"/observatory/policies/versions/[policyVersionId]">),
    );

    expect(screen.getByText("View Profile")).toBeTruthy();
    expect(screen.getByTestId("jobs-card")).toBeTruthy();
  });
});
