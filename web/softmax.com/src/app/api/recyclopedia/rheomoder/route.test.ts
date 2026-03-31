import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

const answerRheomodeQuestionMock = vi.fn();
const getPostSourceMock = vi.fn();

vi.mock("@/lib/recyclopedia/chat", () => ({
  answerRheomodeQuestion: answerRheomodeQuestionMock,
}));

vi.mock("@/lib/recyclopedia/analytics", () => ({
  buildRecyclopediaLlmAnalytics: vi.fn((args) => ({
    context: {
      requestHeaders: args.requestHeaders,
      distinctId: args.distinctId ?? null,
      sessionId: args.sessionId ?? "generated-session",
      traceId: args.traceId ?? "generated-trace",
    },
    properties: {
      feature: "recyclopedia",
      chatbot_name: args.chatbotName,
      page_path: args.pagePath ?? null,
      has_selection: args.hasSelection,
    },
  })),
}));

vi.mock("@/app/(main)/blog/utils", () => ({
  getPostSource: getPostSourceMock,
}));

describe("/api/recyclopedia/rheomoder", () => {
  beforeEach(() => {
    answerRheomodeQuestionMock.mockReset();
    getPostSourceMock.mockReset();
    getPostSourceMock.mockResolvedValue("Rheomode reference article.");
  });

  it("uses page context and selection text", async () => {
    answerRheomodeQuestionMock.mockResolvedValue(
      "Mistaking happens through model flowing.",
    );

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3004/api/recyclopedia/rheomoder", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia",
          pageContext: "This page explains recyclable interfaces.",
          selectionText: "The model makes mistakes.",
          question: "Convert this selection to rheomode.",
          analytics: {
            distinctId: "anon-123",
            sessionId: "session-123",
            traceId: "trace-123",
            pagePath: "/recyclopedia",
          },
        }),
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      answer: "Mistaking happens through model flowing.",
      hasSelection: true,
    });
    expect(getPostSourceMock).toHaveBeenCalledWith("rheomode");
    expect(answerRheomodeQuestionMock).toHaveBeenCalledWith(
      expect.objectContaining({
        pageTitle: "Recyclopedia",
        selectionText: "The model makes mistakes.",
        analytics: {
          context: {
            requestHeaders: expect.any(Headers),
            distinctId: "anon-123",
            sessionId: "session-123",
            traceId: "trace-123",
          },
          properties: {
            feature: "recyclopedia",
            chatbot_name: "rheomoder",
            page_path: "/recyclopedia",
            has_selection: true,
          },
        },
      }),
    );
  });

  it("rejects invalid input", async () => {
    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3004/api/recyclopedia/rheomoder", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "",
          pageContext: "",
          question: "",
          analytics: {
            distinctId: "anon-123",
            sessionId: "session-123",
            traceId: "trace-123",
            pagePath: "/recyclopedia",
          },
        }),
      }),
    );

    expect(response.status).toBe(400);
  });

  it("accepts missing analytics ids", async () => {
    answerRheomodeQuestionMock.mockResolvedValue("Flowing happens.");

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3004/api/recyclopedia/rheomoder", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia",
          pageContext: "This page explains recyclable interfaces.",
          question: "Convert this page to rheomode.",
          analytics: {
            distinctId: null,
            sessionId: null,
            traceId: null,
            pagePath: "/recyclopedia?mode=test",
          },
        }),
      }),
    );

    expect(response.status).toBe(200);
    expect(answerRheomodeQuestionMock).toHaveBeenCalledWith(
      expect.objectContaining({
        analytics: expect.objectContaining({
          context: expect.objectContaining({
            distinctId: null,
            sessionId: "generated-session",
            traceId: "generated-trace",
          }),
          properties: {
            feature: "recyclopedia",
            chatbot_name: "rheomoder",
            page_path: "/recyclopedia?mode=test",
            has_selection: false,
          },
        }),
      }),
    );
  });
});
