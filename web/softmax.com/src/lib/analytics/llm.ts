import "server-only";

import { PostHog } from "posthog-node";

import { POSTHOG_HOST } from "@/lib/analytics/posthog-config";
import { ANALYTICS_SURFACES } from "@/lib/analytics/surfaces";
import {
  getRequestPosthogProjectKey,
  type AnalyticsRequestHeaders,
} from "@/lib/analytics/posthog-server";

type LlmAnalyticsContext = {
  requestHeaders?: AnalyticsRequestHeaders | null;
  distinctId?: string | null;
  sessionId: string;
  traceId: string;
};

type LlmAnalyticsProperties = Record<
  string,
  string | number | boolean | null | undefined
>;

type LlmConversationMessage = {
  role: "user" | "assistant";
  content: string;
};

function inferProviderFromModelId(modelId: string) {
  const normalizedModelId = modelId.toLowerCase();

  if (
    normalizedModelId.includes("anthropic") ||
    normalizedModelId.includes("claude")
  ) {
    return "anthropic";
  }
  if (
    normalizedModelId.includes("nova") ||
    normalizedModelId.includes("titan")
  ) {
    return "amazon";
  }
  return "bedrock";
}

function createTextMessage(
  role: "system" | "user" | "assistant",
  text: string,
) {
  return {
    role,
    content: [{ type: "text" as const, text }],
  };
}

async function captureLlmGeneration({
  context,
  properties,
  modelId,
  systemPrompt,
  messages,
  answer,
  inputTokens,
  outputTokens,
  latencySeconds,
  error,
}: {
  context: LlmAnalyticsContext;
  properties?: LlmAnalyticsProperties;
  modelId: string;
  systemPrompt: string;
  messages: LlmConversationMessage[];
  answer?: string;
  inputTokens?: number;
  outputTokens?: number;
  latencySeconds: number;
  error?: unknown;
}) {
  const posthog = new PostHog(
    getRequestPosthogProjectKey(context.requestHeaders),
    {
      host: POSTHOG_HOST,
    },
  );

  try {
    posthog.capture({
      distinctId: context.distinctId ?? context.traceId,
      event: "$ai_generation",
      properties: {
        $ai_trace_id: context.traceId,
        $ai_session_id: context.sessionId,
        $ai_model: modelId,
        $ai_provider: inferProviderFromModelId(modelId),
        $ai_input: [
          createTextMessage("system", systemPrompt),
          ...messages.map((message) =>
            createTextMessage(message.role, message.content),
          ),
        ],
        ...(answer
          ? {
              $ai_output_choices: [createTextMessage("assistant", answer)],
            }
          : {}),
        ...(typeof inputTokens === "number"
          ? { $ai_input_tokens: inputTokens }
          : {}),
        ...(typeof outputTokens === "number"
          ? { $ai_output_tokens: outputTokens }
          : {}),
        $ai_latency: latencySeconds,
        $ai_is_error: Boolean(error),
        ...(error
          ? {
              $ai_error:
                error instanceof Error ? error.message : JSON.stringify(error),
            }
          : {}),
        surface: ANALYTICS_SURFACES.mainSite,
        ...properties,
      },
    });

    await posthog.shutdown();
  } catch (captureError) {
    console.error("Failed to capture Bedrock LLM analytics event", {
      traceId: context.traceId,
      distinctId: context.distinctId,
      captureError,
    });
  }
}

export { captureLlmGeneration };
export type {
  LlmAnalyticsContext,
  LlmAnalyticsProperties,
  LlmConversationMessage,
};
