import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

const askBedrockMock = vi.fn();
const getPostSourceMock = vi.fn();

vi.mock("@/lib/recyclopedia/llm", () => ({
  askBedrock: askBedrockMock,
  BEDROCK_MODEL_IDS: {
    haiku: "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_HAIKU_PROFILE_ARN",
    sonnet:
      "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_SONNET_PROFILE_ARN",
    opus: "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_OPUS_PROFILE_ARN",
  },
}));

vi.mock("@/app/(main)/blog/utils", () => ({
  getPostSource: getPostSourceMock,
}));

describe("/api/rheomode/chat", () => {
  beforeEach(() => {
    askBedrockMock.mockReset();
    getPostSourceMock.mockReset();
    getPostSourceMock.mockResolvedValue("Rheomode reference article.");
  });

  it("uses page context and selection text", async () => {
    askBedrockMock.mockResolvedValue(
      "Mistaking happens through model flowing.",
    );

    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3004/api/rheomode/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "Recyclopedia",
          pageContext: "This page explains recyclable interfaces.",
          selectionText: "The model makes mistakes.",
          question: "Convert this selection to rheomode.",
        }),
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      answer: "Mistaking happens through model flowing.",
      selectionUsed: true,
      model: "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_OPUS_PROFILE_ARN",
    });
    expect(getPostSourceMock).toHaveBeenCalledWith("rheomode");
    expect(askBedrockMock).toHaveBeenCalledWith(
      expect.objectContaining({
        modelId:
          "TODO_REPLACE_WITH_TERRAFORM_APPLIED_SOFTMAX_COM_OPUS_PROFILE_ARN",
        additionalModelRequestFields: {
          thinking: {
            type: "adaptive",
          },
        },
      }),
    );
  });

  it("rejects invalid input", async () => {
    const { POST } = await import("./route");
    const response = await POST(
      new Request("http://localhost:3004/api/rheomode/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          pageTitle: "",
          pageContext: "",
          question: "",
        }),
      }),
    );

    expect(response.status).toBe(400);
  });
});
