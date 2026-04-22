import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const updateFeedbackTextCommentMock = vi.fn();
const deleteFeedbackTextCommentMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  updateFeedbackTextComment: updateFeedbackTextCommentMock,
  deleteFeedbackTextComment: deleteFeedbackTextCommentMock,
}));

describe("/api/feedback/text-comments/[id]", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    updateFeedbackTextCommentMock.mockReset();
    deleteFeedbackTextCommentMock.mockReset();
  });

  it("updates a text comment for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    updateFeedbackTextCommentMock.mockResolvedValue({
      kind: "success",
      value: {
        id: "tc_123",
        body: "Updated text comment",
      },
    });

    const { PATCH } = await import("./route");
    const response = await PATCH(
      new NextRequest("https://softmax.com/api/feedback/text-comments/tc_123", {
        method: "PATCH",
        body: JSON.stringify({ body: "Updated text comment" }),
        headers: { "Content-Type": "application/json" },
      }),
      { params: Promise.resolve({ id: "tc_123" }) },
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      textComment: {
        id: "tc_123",
        body: "Updated text comment",
      },
    });
    expect(updateFeedbackTextCommentMock).toHaveBeenCalledWith({
      id: "tc_123",
      viewerId: "u_123",
      body: "Updated text comment",
    });
  });

  it("deletes a text comment for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    deleteFeedbackTextCommentMock.mockResolvedValue({
      kind: "success",
    });

    const { DELETE } = await import("./route");
    const response = await DELETE(
      new NextRequest("https://softmax.com/api/feedback/text-comments/tc_123", {
        method: "DELETE",
      }),
      { params: Promise.resolve({ id: "tc_123" }) },
    );

    expect(response.status).toBe(204);
    expect(deleteFeedbackTextCommentMock).toHaveBeenCalledWith({
      id: "tc_123",
      viewerId: "u_123",
    });
  });
});
