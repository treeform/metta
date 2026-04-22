import { beforeEach, describe, expect, it, vi } from "vitest";

const loadFeedbackViewerMock = vi.fn();

vi.mock("server-only", () => ({}));
vi.mock("@/feedback/auth", () => ({
  loadFeedbackViewer: loadFeedbackViewerMock,
}));

describe("/api/feedback/viewer", () => {
  beforeEach(() => {
    loadFeedbackViewerMock.mockReset();
  });

  it("returns the current feedback viewer state", async () => {
    loadFeedbackViewerMock.mockResolvedValue({
      isAuthenticated: true,
      isSoftmaxTeamMember: true,
      user: {
        id: "u_123",
        email: "user@example.com",
        name: "Feedback User",
      },
    });

    const { GET } = await import("./route");
    const response = await GET();

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      isAuthenticated: true,
      isSoftmaxTeamMember: true,
      user: {
        id: "u_123",
        email: "user@example.com",
        name: "Feedback User",
      },
    });
  });
});
