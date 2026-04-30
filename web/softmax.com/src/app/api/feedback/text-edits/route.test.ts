import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const createFeedbackTextEditMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  createFeedbackTextEdit: createFeedbackTextEditMock,
}));

describe("/api/feedback/text-edits", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    createFeedbackTextEditMock.mockReset();
  });

  it("creates a text edit for any team member", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    createFeedbackTextEditMock.mockResolvedValue({
      id: "te_123",
      afterText: "Sharper headline",
    });

    const { POST } = await import("./route");
    const response = await POST(
      new NextRequest("https://softmax.com/api/feedback/text-edits", {
        method: "POST",
        body: JSON.stringify({
          sessionId: "fb_123",
          pageRoute: "/",
          pageUrl: "https://softmax.com/?feedback=fb_123",
          selector: "#headline",
          targetText: "Original headline",
          rectX: 10,
          rectY: 20,
          rectWidth: 220,
          rectHeight: 36,
          viewportWidth: 1280,
          viewportHeight: 720,
          beforeText: "Original headline",
          afterText: "Sharper headline",
        }),
        headers: { "Content-Type": "application/json" },
      }),
    );

    expect(response.status).toBe(201);
    await expect(response.json()).resolves.toEqual({
      textEdit: {
        id: "te_123",
        afterText: "Sharper headline",
      },
    });
    expect(createFeedbackTextEditMock).toHaveBeenCalledWith({
      authorId: "u_123",
      sessionId: "fb_123",
      pageRoute: "/",
      pageUrl: "https://softmax.com/?feedback=fb_123",
      selector: "#headline",
      targetText: "Original headline",
      rectX: 10,
      rectY: 20,
      rectWidth: 220,
      rectHeight: 36,
      viewportWidth: 1280,
      viewportHeight: 720,
      beforeText: "Original headline",
      afterText: "Sharper headline",
    });
  });
});
