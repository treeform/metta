import "server-only";

import {
  BedrockRuntimeClient,
  ConverseCommand,
  type ConverseCommandInput,
  type ContentBlock,
} from "@aws-sdk/client-bedrock-runtime";

import {
  captureLlmGeneration,
  type LlmConversationMessage,
  type LlmAnalyticsContext,
  type LlmAnalyticsProperties,
} from "@/lib/analytics/llm";

const DEFAULT_BEDROCK_REGION =
  process.env.AWS_REGION ?? process.env.AWS_DEFAULT_REGION ?? "us-east-1";

const runtimeClient = new BedrockRuntimeClient({
  region: DEFAULT_BEDROCK_REGION,
});

export const BEDROCK_MODEL_IDS = {
  haiku:
    "arn:aws:bedrock:us-east-1:751442549699:application-inference-profile/ofev5tg1f9fn",
  sonnet:
    "arn:aws:bedrock:us-east-1:751442549699:application-inference-profile/h1r0063qq5lr",
  opus: "arn:aws:bedrock:us-east-1:751442549699:application-inference-profile/2dudlje08q7f",
} as const;

export type BedrockModelId =
  (typeof BEDROCK_MODEL_IDS)[keyof typeof BEDROCK_MODEL_IDS];

export type BedrockAnalytics = {
  context: LlmAnalyticsContext;
  properties?: LlmAnalyticsProperties;
};

export async function askBedrock({
  systemPrompt,
  messages,
  maxTokens = 700,
  temperature = 0.2,
  modelId,
  additionalModelRequestFields,
  analytics,
}: {
  systemPrompt: string;
  messages: LlmConversationMessage[];
  maxTokens?: number;
  temperature?: number;
  modelId: BedrockModelId;
  additionalModelRequestFields?: ConverseCommandInput["additionalModelRequestFields"];
  analytics?: BedrockAnalytics;
}): Promise<string> {
  const commandInput: ConverseCommandInput = {
    modelId,
    system: [{ text: systemPrompt }],
    messages: messages.map((message) => ({
      role: message.role,
      content: [{ text: message.content }],
    })),
    inferenceConfig: {
      maxTokens,
      temperature,
    },
    ...(additionalModelRequestFields ? { additionalModelRequestFields } : {}),
  };
  const startedAt = performance.now();

  try {
    const response = await runtimeClient.send(
      new ConverseCommand(commandInput),
    );

    const text = response.output?.message?.content
      ?.filter((part: ContentBlock) => "text" in part)
      .map((part: ContentBlock) => part.text)
      .join("")
      .trim();

    if (!text) {
      throw new Error("Bedrock returned no text output");
    }

    if (analytics) {
      await captureLlmGeneration({
        context: analytics.context,
        properties: analytics.properties,
        modelId,
        systemPrompt,
        messages,
        answer: text,
        inputTokens: response.usage?.inputTokens,
        outputTokens: response.usage?.outputTokens,
        latencySeconds: (performance.now() - startedAt) / 1000,
      });
    }

    return text;
  } catch (error) {
    if (analytics) {
      await captureLlmGeneration({
        context: analytics.context,
        properties: analytics.properties,
        modelId,
        systemPrompt,
        messages,
        latencySeconds: (performance.now() - startedAt) / 1000,
        error,
      });
    }
    throw error;
  }
}
