import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const updateFeedbackTextEditMock = vi.fn();
const deleteFeedbackTextEditMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  updateFeedbackTextEdit: updateFeedbackTextEditMock,
  deleteFeedbackTextEdit: deleteFeedbackTextEditMock,
}));

describe("/api/feedback/text-edits/[id]", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    updateFeedbackTextEditMock.mockReset();
    deleteFeedbackTextEditMock.mockReset();
  });

  it("updates a text edit for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    updateFeedbackTextEditMock.mockResolvedValue({
      kind: "success",
      value: {
        id: "te_123",
        afterText: "Updated text",
      },
    });

    const { PATCH } = await import("./route");
    const response = await PATCH(
      new NextRequest("https://softmax.com/api/feedback/text-edits/te_123", {
        method: "PATCH",
        body: JSON.stringify({
          pageRoute: "/media",
          pageUrl: "https://softmax.com/media?feedback=fs_123",
          selector: "#hero",
          targetText: "Original text",
          rectX: 10,
          rectY: 20,
          rectWidth: 200,
          rectHeight: 32,
          viewportWidth: 1200,
          viewportHeight: 800,
          afterText: "Updated text",
        }),
        headers: { "Content-Type": "application/json" },
      }),
      { params: Promise.resolve({ id: "te_123" }) },
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      textEdit: {
        id: "te_123",
        afterText: "Updated text",
      },
    });
    expect(updateFeedbackTextEditMock).toHaveBeenCalledWith({
      id: "te_123",
      viewerId: "u_123",
      pageRoute: "/media",
      pageUrl: "https://softmax.com/media?feedback=fs_123",
      selector: "#hero",
      targetText: "Original text",
      rectX: 10,
      rectY: 20,
      rectWidth: 200,
      rectHeight: 32,
      viewportWidth: 1200,
      viewportHeight: 800,
      afterText: "Updated text",
    });
  });

  it("deletes a text edit for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    deleteFeedbackTextEditMock.mockResolvedValue({
      kind: "success",
    });

    const { DELETE } = await import("./route");
    const response = await DELETE(
      new NextRequest("https://softmax.com/api/feedback/text-edits/te_123", {
        method: "DELETE",
      }),
      { params: Promise.resolve({ id: "te_123" }) },
    );

    expect(response.status).toBe(204);
    expect(deleteFeedbackTextEditMock).toHaveBeenCalledWith({
      id: "te_123",
      viewerId: "u_123",
    });
  });
});
