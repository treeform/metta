import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

const answerRheomoderQuestionMock = vi.fn();
const getNoteMock = vi.fn();
const getNoteSourceMock = vi.fn();

vi.mock("@/lib/recyclopedia/rheomoder", () => ({
  answerRheomoderQuestion: answerRheomoderQuestionMock,
}));

vi.mock("@/lib/recyclopedia/buildAnalytics", () => ({
  buildAnalyticsIfComplete: vi.fn((args) =>
    args.distinctId && args.sessionId && args.traceId
      ? {
          distinctId: args.distinctId,
          sessionId: args.sessionId,
          traceId: args.traceId,
          properties: {
            feature: "recyclopedia",
            chatbot_name: args.chatbotName,
            page_path: args.pagePath ?? null,
            has_selection: args.hasSelection,
          },
        }
      : null,
  ),
}));

vi.mock("@/app/(main)/recyclopedia/utils", () => ({
  getNote: getNoteMock,
  getNoteSource: getNoteSourceMock,
}));

describe("/api/recyclopedia/rheomoder", () => {
  beforeEach(() => {
    answerRheomoderQuestionMock.mockReset();
    getNoteMock.mockReset();
    getNoteSourceMock.mockReset();
    getNoteMock.mockResolvedValue({
      frontmatter: { title: "Recyclopedia" },
    });
    getNoteSourceMock.mockResolvedValue(
      "---\ntitle: Recyclopedia\n---\n\nThis note is about recyclable interfaces.",
    );
  });

  it("uses page context and selection text", async () => {
    answerRheomoderQuestionMock.mockResolvedValue(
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
    expect(answerRheomoderQuestionMock).toHaveBeenCalledWith(
      expect.objectContaining({
        pageTitle: "Recyclopedia",
        pageContext: "This page explains recyclable interfaces.",
        selectionText: "The model makes mistakes.",
        question: "Convert this selection to rheomode.",
        history: [],
        rheomodeSource: "Rheomode reference article.",
        analytics: {
          distinctId: "anon-123",
          sessionId: "session-123",
          traceId: "trace-123",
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

  it("accepts slug-based note context too", async () => {
    answerRheomoderQuestionMock.mockResolvedValue("Flowing note rewrite.");

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3004/api/recyclopedia/rheomoder", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          slug: "recyclopedia",
          question: "Rheomode this note.",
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
    expect(answerRheomoderQuestionMock).toHaveBeenCalledWith(
      expect.objectContaining({
        pageTitle: "Recyclopedia",
        pageContext:
          "---\ntitle: Recyclopedia\n---\n\nThis note is about recyclable interfaces.",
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

  it("skips llm analytics when any analytics id is missing", async () => {
    answerRheomoderQuestionMock.mockResolvedValue("Flowing happens.");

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
            distinctId: "anon-123",
            sessionId: null,
            traceId: "trace-123",
            pagePath: "/recyclopedia?mode=test",
          },
        }),
      }),
    );

    expect(response.status).toBe(200);
    expect(answerRheomoderQuestionMock).toHaveBeenCalledWith(
      expect.objectContaining({
        analytics: null,
      }),
    );
  });
});
