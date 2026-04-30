import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadFeedbackApiTeamMemberMock = vi.fn();
const loadFeedbackSessionExportDataMock = vi.fn();

vi.mock("@/feedback/apiAuth", () => ({
  FEEDBACK_NO_STORE_HEADERS: {
    "Cache-Control": "no-store, max-age=0",
  },
  loadFeedbackApiTeamMember: loadFeedbackApiTeamMemberMock,
}));

vi.mock("@/feedback/service", () => ({
  loadFeedbackSessionExportData: loadFeedbackSessionExportDataMock,
}));

describe("/api/feedback/sessions/[id]/export", () => {
  beforeEach(() => {
    loadFeedbackApiTeamMemberMock.mockReset();
    loadFeedbackSessionExportDataMock.mockReset();
  });

  it("returns the session export payload for a team member", async () => {
    loadFeedbackApiTeamMemberMock.mockResolvedValue({
      response: null,
      viewer: { id: "u_123", isSoftmaxTeamMember: true },
    });
    loadFeedbackSessionExportDataMock.mockResolvedValue({
      session: {
        id: "fb_123",
        name: "Homepage review",
      },
      comments: [],
      textComments: [],
      textEdits: [],
    });

    const { GET } = await import("./route");
    const response = await GET(
      new NextRequest(
        "https://softmax.com/api/feedback/sessions/fb_123/export",
      ),
      { params: Promise.resolve({ id: "fb_123" }) },
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      sessionExport: {
        session: {
          id: "fb_123",
          name: "Homepage review",
        },
        comments: [],
        textComments: [],
        textEdits: [],
      },
    });
    expect(loadFeedbackSessionExportDataMock).toHaveBeenCalledWith({
      sessionId: "fb_123",
      viewerId: "u_123",
    });
  });
});
