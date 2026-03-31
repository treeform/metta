import { beforeEach, describe, expect, it, vi } from "vitest";

const converseSendMock = vi.fn();
const posthogCaptureMock = vi.fn();
const posthogShutdownMock = vi.fn();

vi.mock("server-only", () => ({}));
vi.mock("posthog-node", () => ({
  PostHog: class {
    capture = posthogCaptureMock;
    shutdown = posthogShutdownMock;
  },
}));

vi.mock("@aws-sdk/client-bedrock-runtime", () => ({
  BedrockRuntimeClient: class {
    send = converseSendMock;
  },
  ConverseCommand: class {
    input: unknown;

    constructor(input: unknown) {
      this.input = input;
    }
  },
}));

vi.mock("@/app/(main)/recyclopedia/utils", () => ({
  getNote: vi.fn(async () => ({
    frontmatter: { title: "Recyclopedia" },
  })),
  getNoteSource: vi.fn(
    async () =>
      "---\ntitle: Recyclopedia\n---\n\nThis note is about recyclable interfaces.",
  ),
}));

describe("/api/recyclopedia/explainer", () => {
  beforeEach(() => {
    converseSendMock.mockReset();
    posthogCaptureMock.mockReset();
    posthogShutdownMock.mockReset();
    posthogShutdownMock.mockResolvedValue(undefined);
  });

  it("returns the Bedrock answer for a note question", async () => {
    converseSendMock.mockResolvedValue({
      output: {
        message: {
          content: [
            { text: "The note says recyclable interfaces preserve reuse." },
          ],
        },
      },
    });

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3002/api/recyclopedia/explainer", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          slug: "recyclopedia",
          question: "What is this note about?",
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
      slug: "recyclopedia",
      answer: "The note says recyclable interfaces preserve reuse.",
      hasSelection: false,
    });
  });

  it("rejects invalid input", async () => {
    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3002/api/recyclopedia/explainer", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          slug: "",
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

  it("accepts explicit page context", async () => {
    converseSendMock.mockResolvedValue({
      output: {
        message: {
          content: [{ text: "This page lists featured notes." }],
        },
      },
    });

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3002/api/recyclopedia/explainer", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia Index",
          pageContext: "This page lists featured notes.",
          question: "What page is this?",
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
      slug: null,
      answer: "This page lists featured notes.",
      hasSelection: false,
    });
  });

  it("accepts selection text", async () => {
    converseSendMock.mockResolvedValue({
      output: {
        message: {
          content: [
            {
              text: "The selection says recyclable interfaces preserve reuse.",
            },
          ],
        },
      },
    });

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3002/api/recyclopedia/explainer", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia Index",
          pageContext: "This page lists featured notes.",
          selectionText: "recyclable interfaces preserve reuse",
          question: "What does this selection say?",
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
      slug: null,
      answer: "The selection says recyclable interfaces preserve reuse.",
      hasSelection: true,
    });
  });

  it("sends prior turns to Bedrock for multi-turn chat", async () => {
    converseSendMock.mockResolvedValue({
      output: {
        message: {
          content: [{ text: "It still refers to recyclable interfaces." }],
        },
      },
    });

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3002/api/recyclopedia/explainer", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia Index",
          pageContext: "This page lists featured notes.",
          question: "What about the second paragraph?",
          messages: [
            { role: "user", content: "What is this page about?" },
            { role: "assistant", content: "It lists featured notes." },
          ],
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
    expect(converseSendMock).toHaveBeenCalledWith(
      expect.objectContaining({
        input: expect.objectContaining({
          messages: [
            expect.objectContaining({
              role: "user",
              content: [
                {
                  text: expect.stringContaining("Note source:"),
                },
              ],
            }),
            {
              role: "user",
              content: [{ text: "What is this page about?" }],
            },
            {
              role: "assistant",
              content: [{ text: "It lists featured notes." }],
            },
            {
              role: "user",
              content: [{ text: "What about the second paragraph?" }],
            },
          ],
        }),
      }),
    );
  });
});
