import "server-only";
import type { LlmAnalyticsContext } from "@/lib/analytics/llm";

function normalizeRecyclopediaPagePath(pagePath: string | null) {
  if (pagePath === null) {
    return null;
  }

  return new URL(pagePath, "https://softmax.com").pathname;
}

export function buildAnalyticsIfComplete({
  distinctId,
  sessionId,
  traceId,
  pagePath,
  hasSelection,
  chatbotName,
}: {
  distinctId: string | null;
  sessionId: string | null;
  traceId: string | null;
  pagePath: string | null;
  hasSelection: boolean;
  chatbotName: "explainer" | "rheomoder";
}): LlmAnalyticsContext | null {
  if (distinctId === null || sessionId === null || traceId === null) {
    return null;
  }

  const normalizedPagePath = normalizeRecyclopediaPagePath(pagePath);

  return {
    distinctId,
    sessionId,
    traceId,
    properties: {
      feature: "recyclopedia",
      chatbot_name: chatbotName,
      ...(normalizedPagePath ? { page_path: normalizedPagePath } : {}),
      has_selection: hasSelection,
    },
  };
}
