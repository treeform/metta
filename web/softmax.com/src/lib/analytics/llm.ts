import "server-only";

import { PostHog } from "posthog-node";

import {
  POSTHOG_HOST,
  POSTHOG_PROJECT_KEY,
} from "@/lib/analytics/posthog-config";
import { ANALYTICS_SURFACES } from "@/lib/analytics/surfaces";

export type LlmAnalyticsContext = {
  distinctId: string;
  sessionId: string;
  traceId: string;
  properties: Record<string, string | number | boolean | null | undefined>;
};

export type LlmConversationMessage = {
  role: "user" | "assistant";
  content: string;
};

function createTextMessage(
  role: "system" | "user" | "assistant",
  text: string,
) {
  return {
    role,
    content: [{ type: "text" as const, text }],
  };
}

export async function captureLlmGeneration({
  analytics,
  modelId,
  systemPrompt,
  messages,
  answer,
  inputTokens,
  outputTokens,
  latencySeconds,
  error,
}: {
  analytics: LlmAnalyticsContext;
  modelId: string;
  systemPrompt: string;
  messages: LlmConversationMessage[];
  answer?: string;
  inputTokens?: number;
  outputTokens?: number;
  latencySeconds: number;
  error?: unknown;
}) {
  const posthog = new PostHog(POSTHOG_PROJECT_KEY, { host: POSTHOG_HOST });

  try {
    posthog.capture({
      distinctId: analytics.distinctId,
      event: "$ai_generation",
      properties: {
        $ai_trace_id: analytics.traceId,
        $ai_session_id: analytics.sessionId,
        $ai_model: modelId,
        $ai_provider: "anthropic",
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
        ...analytics.properties,
      },
    });
  } catch (captureError) {
    console.error("Failed to capture Bedrock LLM analytics event", {
      traceId: analytics.traceId,
      distinctId: analytics.distinctId,
      captureError,
    });
  } finally {
    try {
      await posthog.shutdown();
    } catch (shutdownError) {
      console.error("Failed to shut down PostHog after LLM analytics capture", {
        traceId: analytics.traceId,
        distinctId: analytics.distinctId,
        shutdownError,
      });
    }
  }
}
