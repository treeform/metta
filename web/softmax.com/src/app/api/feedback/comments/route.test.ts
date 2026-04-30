import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const createFeedbackCommentMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  createFeedbackComment: createFeedbackCommentMock,
}));

describe("/api/feedback/comments", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    createFeedbackCommentMock.mockReset();
  });

  it("creates a comment for any team member", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    createFeedbackCommentMock.mockResolvedValue({
      id: "fc_123",
      body: "Needs a stronger intro.",
    });

    const { POST } = await import("./route");
    const response = await POST(
      new NextRequest("https://softmax.com/api/feedback/comments", {
        method: "POST",
        body: JSON.stringify({
          sessionId: "fb_123",
          pageRoute: "/mission",
          pageUrl: "https://softmax.com/mission?feedback=fb_123",
          selector: "#hero",
          targetText: "Mission",
          rectX: 10,
          rectY: 20,
          rectWidth: 180,
          rectHeight: 32,
          viewportWidth: 1280,
          viewportHeight: 720,
          body: "Needs a stronger intro.",
        }),
        headers: { "Content-Type": "application/json" },
      }),
    );

    expect(response.status).toBe(201);
    await expect(response.json()).resolves.toEqual({
      comment: {
        id: "fc_123",
        body: "Needs a stronger intro.",
      },
    });
    expect(createFeedbackCommentMock).toHaveBeenCalledWith({
      authorId: "u_123",
      sessionId: "fb_123",
      pageRoute: "/mission",
      pageUrl: "https://softmax.com/mission?feedback=fb_123",
      selector: "#hero",
      targetText: "Mission",
      rectX: 10,
      rectY: 20,
      rectWidth: 180,
      rectHeight: 32,
      viewportWidth: 1280,
      viewportHeight: 720,
      body: "Needs a stronger intro.",
    });
  });
});
