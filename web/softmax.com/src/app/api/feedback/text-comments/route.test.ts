import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const createFeedbackTextCommentMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  createFeedbackTextComment: createFeedbackTextCommentMock,
}));

describe("/api/feedback/text-comments", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    createFeedbackTextCommentMock.mockReset();
  });

  it("creates a text selection comment for any team member", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    createFeedbackTextCommentMock.mockResolvedValue({
      id: "tc_123",
      body: "This wording is strong.",
    });

    const { POST } = await import("./route");
    const response = await POST(
      new NextRequest("https://softmax.com/api/feedback/text-comments", {
        method: "POST",
        body: JSON.stringify({
          sessionId: "fb_123",
          pageRoute: "/",
          pageUrl: "https://softmax.com/",
          anchorSelector: "#hero",
          selectedText: "Scaling alignment",
          quotePrefix: "Softmax is ",
          quoteSuffix: " with agents",
          startOffset: 11,
          endOffset: 28,
          rectX: 10,
          rectY: 20,
          rectWidth: 50,
          rectHeight: 18,
          viewportWidth: 1280,
          viewportHeight: 720,
          body: "This wording is strong.",
        }),
        headers: { "Content-Type": "application/json" },
      }),
    );

    expect(response.status).toBe(201);
    await expect(response.json()).resolves.toEqual({
      textComment: {
        id: "tc_123",
        body: "This wording is strong.",
      },
    });
    expect(createFeedbackTextCommentMock).toHaveBeenCalledWith({
      authorId: "u_123",
      sessionId: "fb_123",
      pageRoute: "/",
      pageUrl: "https://softmax.com/",
      anchorSelector: "#hero",
      selectedText: "Scaling alignment",
      quotePrefix: "Softmax is ",
      quoteSuffix: " with agents",
      startOffset: 11,
      endOffset: 28,
      rectX: 10,
      rectY: 20,
      rectWidth: 50,
      rectHeight: 18,
      viewportWidth: 1280,
      viewportHeight: 720,
      body: "This wording is strong.",
    });
  });
});
