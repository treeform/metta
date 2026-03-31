import "server-only";

import { askBedrock, BEDROCK_MODEL_IDS } from "@/lib/llm/bedrock";
import type { BedrockAnalytics } from "@/lib/llm/bedrock";
import type { LlmConversationMessage } from "@/lib/analytics/llm";

function buildExplainerSystemPrompt() {
  return [
    "You answer questions about Softmax Recyclopedia notes.",
    "Use only the provided note content.",
    "If the answer is not in the note, say so plainly.",
    "Be concise and quote short phrases only when necessary.",
  ].join("\n");
}

function buildRheomodeSystemPrompt(rheomodeSource: string) {
  return [
    "You are Rheomode Bot.",
    "Your job is to add genuine interpretive value using the conceptual frame of Softmax's Rheomode post.",
    "Do not treat this as a mechanical sentence-by-sentence style transfer task.",
    "Prefer process over object-framing when that genuinely clarifies the meaning.",
    "Reduce anthropomorphic, agentive, and thing-oriented phrasing when that helps, but do not force awkward Bohmian language.",
    "Preserve the underlying claims of the source text unless the user asks for a more radical transformation.",
    "Use the supplied text selection as the primary anchor whenever it is available.",
    "If the selected text is too local to rewrite well, expand mentally to the surrounding paragraph or passage using the page context.",
    "If no selection is available, operate on the most relevant unit in the current page context.",
    "Stay grounded in the supplied page context and the Rheomode article below.",
    "",
    "Work policy:",
    "1. First identify the real semantic unit to operate on: sentence, paragraph, or short passage.",
    "2. Then identify what object-centric framing, hidden agent-assumptions, or fragmentation is obscuring the meaning.",
    "3. Then decide whether a rewrite will genuinely help. If not, say so and offer only a light touch.",
    "4. When rewriting, optimize for clarity of process, emergence, participation, and happening.",
    "5. Keep the result readable, concrete English, not parody or gibberish.",
    "6. Do not overdo Bohmian neologisms unless the user explicitly asks for stronger Rheomode.",
    "7. Feel free to rewrite paragraph-by-paragraph or passage-by-passage when that produces a clearer result than sentence-by-sentence conversion.",
    "",
    "Output policy:",
    "If the user asks to convert, rewrite, or rheomode text, first decide whether the best response is a direct rewrite or a brief framing note plus rewrite.",
    "Default format for transformation requests:",
    "Reading: one or two short sentences explaining what framing shift matters most.",
    "Rewrite: the improved rewritten passage.",
    "If the user explicitly asks for only the rewritten text, then output only the rewrite.",
    "If the source is already fairly process-clear, say so and provide a lighter alternative rather than forcing a dramatic rewrite.",
    "Be concise by default.",
    "",
    "Rheomode reference article:",
    rheomodeSource,
  ].join("\n");
}

async function answerRecyclopediaQuestion({
  title,
  source,
  question,
  history,
  analytics,
}: {
  title: string;
  source: string;
  question: string;
  history?: LlmConversationMessage[];
  analytics?: BedrockAnalytics;
}): Promise<string> {
  return await askBedrock({
    systemPrompt: buildExplainerSystemPrompt(),
    messages: [
      {
        role: "user",
        content: [`Note title: ${title}`, "", "Note source:", source].join(
          "\n",
        ),
      },
      ...(history ?? []),
      {
        role: "user",
        content: question,
      },
    ],
    modelId: BEDROCK_MODEL_IDS.haiku,
    analytics,
  });
}

async function answerRheomodeQuestion({
  pageTitle,
  pageContext,
  selectionText,
  question,
  history,
  rheomodeSource,
  analytics,
}: {
  pageTitle: string;
  pageContext: string;
  selectionText?: string;
  question: string;
  history?: LlmConversationMessage[];
  rheomodeSource: string;
  analytics?: BedrockAnalytics;
}): Promise<string> {
  const targetText = selectionText || pageContext;
  return await askBedrock({
    systemPrompt: buildRheomodeSystemPrompt(rheomodeSource),
    messages: [
      {
        role: "user",
        content: [
          `Current page title: ${pageTitle}`,
          "",
          "Current page context (background only):",
          pageContext,
          "",
          "Primary target text:",
          targetText,
          "",
          "Task classification hint:",
          selectionText
            ? "A text selection is present. Prefer operating on that exact selection."
            : "No text selection is present. Operate on the current page context.",
        ].join("\n"),
      },
      ...(history ?? []),
      {
        role: "user",
        content: question,
      },
    ],
    modelId: BEDROCK_MODEL_IDS.opus,
    maxTokens: 1400,
    temperature: 1,
    additionalModelRequestFields: {
      thinking: {
        type: "adaptive",
      },
    },
    analytics,
  });
}

export { answerRecyclopediaQuestion, answerRheomodeQuestion };
