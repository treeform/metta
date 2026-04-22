import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const createFeedbackSessionMock = vi.fn();
const listFeedbackSessionsMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  createFeedbackSession: createFeedbackSessionMock,
  listFeedbackSessions: listFeedbackSessionsMock,
}));

describe("/api/feedback/sessions", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    createFeedbackSessionMock.mockReset();
    listFeedbackSessionsMock.mockReset();
  });

  it("lists sessions for authenticated team members", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    listFeedbackSessionsMock.mockResolvedValue([
      {
        id: "fb_123",
        name: "Homepage review",
        createdBy: {
          id: "u_123",
          email: "user@example.com",
          name: "Feedback User",
        },
        createdAt: "2026-04-21T00:00:00.000Z",
        updatedAt: "2026-04-21T00:00:00.000Z",
        archivedAt: null,
        lastActiveRoute: "/",
        pages: [],
        forkedFromId: null,
        forkedFromName: null,
        commentCount: 1,
        textEditCount: 0,
        entryCount: 1,
        canManage: true,
      },
    ]);

    const { GET } = await import("./route");
    const response = await GET();

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      sessions: [
        expect.objectContaining({
          id: "fb_123",
          name: "Homepage review",
        }),
      ],
    });
    expect(listFeedbackSessionsMock).toHaveBeenCalledWith("u_123", {
      includeArchived: true,
    });
  });

  it("creates a session for authenticated team members", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    createFeedbackSessionMock.mockResolvedValue({
      id: "fb_123",
      name: "Homepage review",
    });

    const { POST } = await import("./route");
    const response = await POST(
      new NextRequest("https://softmax.com/api/feedback/sessions", {
        method: "POST",
        body: JSON.stringify({ name: "Homepage review" }),
        headers: { "Content-Type": "application/json" },
      }),
    );

    expect(response.status).toBe(201);
    await expect(response.json()).resolves.toEqual({
      session: {
        id: "fb_123",
        name: "Homepage review",
      },
    });
    expect(createFeedbackSessionMock).toHaveBeenCalledWith({
      createdById: "u_123",
      name: "Homepage review",
    });
  });
});
