import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const updateFeedbackCommentMock = vi.fn();
const deleteFeedbackCommentMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  updateFeedbackComment: updateFeedbackCommentMock,
  deleteFeedbackComment: deleteFeedbackCommentMock,
}));

describe("/api/feedback/comments/[id]", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    updateFeedbackCommentMock.mockReset();
    deleteFeedbackCommentMock.mockReset();
  });

  it("updates a comment for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    updateFeedbackCommentMock.mockResolvedValue({
      kind: "success",
      value: {
        id: "fc_123",
        body: "Updated feedback",
      },
    });

    const { PATCH } = await import("./route");
    const response = await PATCH(
      new NextRequest("https://softmax.com/api/feedback/comments/fc_123", {
        method: "PATCH",
        body: JSON.stringify({ body: "Updated feedback" }),
        headers: { "Content-Type": "application/json" },
      }),
      { params: Promise.resolve({ id: "fc_123" }) },
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      comment: {
        id: "fc_123",
        body: "Updated feedback",
      },
    });
    expect(updateFeedbackCommentMock).toHaveBeenCalledWith({
      id: "fc_123",
      viewerId: "u_123",
      body: "Updated feedback",
    });
  });

  it("deletes a comment for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    deleteFeedbackCommentMock.mockResolvedValue({
      kind: "success",
    });

    const { DELETE } = await import("./route");
    const response = await DELETE(
      new NextRequest("https://softmax.com/api/feedback/comments/fc_123", {
        method: "DELETE",
      }),
      { params: Promise.resolve({ id: "fc_123" }) },
    );

    expect(response.status).toBe(204);
    expect(deleteFeedbackCommentMock).toHaveBeenCalledWith({
      id: "fc_123",
      viewerId: "u_123",
    });
  });
});
