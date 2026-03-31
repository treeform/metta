import "server-only";

import type {
  LlmAnalyticsContext,
  LlmAnalyticsProperties,
} from "@/lib/analytics/llm";

type RecyclopediaChatbot = "explainer" | "rheomoder";

type RecyclopediaLlmAnalytics = {
  context: LlmAnalyticsContext;
  properties: LlmAnalyticsProperties;
};

function normalizeRecyclopediaPagePath(pagePath: string | null | undefined) {
  if (!pagePath) {
    return null;
  }

  return new URL(pagePath, "https://softmax.com").pathname;
}

function buildRecyclopediaLlmAnalytics({
  distinctId,
  sessionId,
  traceId,
  pagePath,
  hasSelection,
  chatbotName,
}: {
  distinctId?: string | null;
  sessionId?: string | null;
  traceId?: string | null;
  pagePath?: string | null;
  hasSelection: boolean;
  chatbotName: RecyclopediaChatbot;
}): RecyclopediaLlmAnalytics {
  const normalizedPagePath = normalizeRecyclopediaPagePath(pagePath);

  return {
    context: {
      distinctId: distinctId ?? null,
      sessionId: sessionId ?? crypto.randomUUID(),
      traceId: traceId ?? crypto.randomUUID(),
    },
    properties: {
      feature: "recyclopedia",
      chatbot_name: chatbotName,
      ...(normalizedPagePath ? { page_path: normalizedPagePath } : {}),
      has_selection: hasSelection,
    },
  };
}

export { buildRecyclopediaLlmAnalytics };
export type { RecyclopediaChatbot, RecyclopediaLlmAnalytics };
