import "server-only";

import type {
  LlmAnalyticsContext,
  LlmConversationMessage,
} from "@/lib/analytics/llm";
import { askBedrock, BEDROCK_MODEL_IDS } from "@/lib/llm/bedrock";

const EXPLAINER_SYSTEM_PROMPT = [
  "You answer questions about Softmax Recyclopedia notes.",
  "Use only the provided note content.",
  "If the answer is not in the note, say so plainly.",
  "Be concise and quote short phrases only when necessary.",
].join("\n");

function buildExplainerMessages({
  pageTitle,
  pageContext,
  selectionText,
  question,
  history,
}: {
  pageTitle: string;
  pageContext: string;
  selectionText: string | null;
  question: string;
  history?: LlmConversationMessage[];
}) {
  const source = selectionText
    ? [
        `Current page title: ${pageTitle}`,
        "",
        "Current page context:",
        pageContext,
        "",
        "Current text selection:",
        selectionText,
      ].join("\n")
    : pageContext;

  return [
    {
      role: "user" as const,
      content: [`Note title: ${pageTitle}`, "", "Note source:", source].join(
        "\n",
      ),
    },
    ...(history ?? []),
    {
      role: "user" as const,
      content: question,
    },
  ];
}

export async function answerExplainerQuestion({
  pageTitle,
  pageContext,
  selectionText,
  question,
  history,
  analytics,
}: {
  pageTitle: string;
  pageContext: string;
  selectionText: string | null;
  question: string;
  history?: LlmConversationMessage[];
  analytics: LlmAnalyticsContext | null;
}): Promise<string> {
  return await askBedrock({
    systemPrompt: EXPLAINER_SYSTEM_PROMPT,
    messages: buildExplainerMessages({
      pageTitle,
      pageContext,
      selectionText,
      question,
      history,
    }),
    modelId: BEDROCK_MODEL_IDS.haiku,
    analytics,
  });
}
