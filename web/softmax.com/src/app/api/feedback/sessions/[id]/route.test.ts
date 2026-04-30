import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const loadFeedbackSessionMock = vi.fn();
const updateFeedbackSessionMock = vi.fn();
const deleteFeedbackSessionMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  deleteFeedbackSession: deleteFeedbackSessionMock,
  loadFeedbackSession: loadFeedbackSessionMock,
  updateFeedbackSession: updateFeedbackSessionMock,
}));

describe("/api/feedback/sessions/[id]", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    loadFeedbackSessionMock.mockReset();
    updateFeedbackSessionMock.mockReset();
    deleteFeedbackSessionMock.mockReset();
  });

  it("updates a session for any team member", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_456", isSoftmaxTeamMember: true },
    });
    loadFeedbackSessionMock.mockResolvedValue({
      id: "fb_123",
      canManage: true,
    });
    updateFeedbackSessionMock.mockResolvedValue({
      id: "fb_123",
      name: "Homepage review",
      archivedAt: null,
    });

    const { PATCH } = await import("./route");
    const response = await PATCH(
      new NextRequest("https://softmax.com/api/feedback/sessions/fb_123", {
        method: "PATCH",
        body: JSON.stringify({ name: "Homepage review" }),
        headers: { "Content-Type": "application/json" },
      }),
      { params: Promise.resolve({ id: "fb_123" }) },
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      session: {
        id: "fb_123",
        name: "Homepage review",
        archivedAt: null,
      },
    });
    expect(updateFeedbackSessionMock).toHaveBeenCalledWith({
      id: "fb_123",
      viewerId: "u_456",
      archived: undefined,
      lastActiveRoute: undefined,
      name: "Homepage review",
    });
  });

  it("deletes a session for the session creator", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    deleteFeedbackSessionMock.mockResolvedValue({
      kind: "success",
    });

    const { DELETE } = await import("./route");
    const response = await DELETE(
      new NextRequest("https://softmax.com/api/feedback/sessions/fb_123", {
        method: "DELETE",
      }),
      { params: Promise.resolve({ id: "fb_123" }) },
    );

    expect(response.status).toBe(204);
    expect(deleteFeedbackSessionMock).toHaveBeenCalledWith({
      id: "fb_123",
      viewerId: "u_123",
    });
  });
});
