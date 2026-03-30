import { beforeEach, describe, expect, it, vi } from "vitest";

const converseSendMock = vi.fn();

vi.mock("server-only", () => ({}));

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

describe("/api/recyclopedia/chat", () => {
  beforeEach(() => {
    converseSendMock.mockReset();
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
      new Request("http://localhost:3002/api/recyclopedia/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          slug: "recyclopedia",
          question: "What is this note about?",
        }),
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      slug: "recyclopedia",
      answer: "The note says recyclable interfaces preserve reuse.",
      selectionUsed: false,
      model:
        "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_HAIKU_PROFILE_ARN",
    });
  });

  it("rejects invalid input", async () => {
    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3002/api/recyclopedia/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          slug: "",
          question: "",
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
      new Request("http://localhost:3002/api/recyclopedia/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia Index",
          pageContext: "This page lists featured notes.",
          question: "What page is this?",
        }),
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      slug: null,
      answer: "This page lists featured notes.",
      selectionUsed: false,
      model:
        "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_HAIKU_PROFILE_ARN",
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
      new Request("http://localhost:3002/api/recyclopedia/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia Index",
          pageContext: "This page lists featured notes.",
          selectionText: "recyclable interfaces preserve reuse",
          question: "What does this selection say?",
        }),
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      slug: null,
      answer: "The selection says recyclable interfaces preserve reuse.",
      selectionUsed: true,
      model:
        "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_HAIKU_PROFILE_ARN",
    });
  });
});
