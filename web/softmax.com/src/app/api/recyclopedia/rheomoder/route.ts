import { NextResponse } from "next/server";
import { z } from "zod";

import { getPostSource } from "@/app/(main)/blog/utils";
import {
  parseRecyclopediaRouteRequest,
  recyclopediaAnalyticsSchema,
  recyclopediaChatMessageSchema,
} from "@/lib/recyclopedia/api";
import { buildRecyclopediaLlmAnalytics } from "@/lib/recyclopedia/analytics";
import { answerRheomodeQuestion } from "@/lib/recyclopedia/chat";

const requestSchema = z.object({
  question: z.string().trim().min(1).max(4000),
  messages: z.array(recyclopediaChatMessageSchema).max(40).default([]),
  pageTitle: z.string().trim().min(1),
  pageContext: z.string().trim().min(1),
  selectionText: z.string().trim().min(1).max(12000).optional(),
  analytics: recyclopediaAnalyticsSchema,
});

export async function POST(request: Request) {
  const parsed = await parseRecyclopediaRouteRequest(request, requestSchema);
  if (!parsed.success) {
    return parsed.response;
  }

  try {
    const hasSelection = Boolean(parsed.data.selectionText);
    const rheomodeSource = await getPostSource("rheomode");
    const answer = await answerRheomodeQuestion({
      pageTitle: parsed.data.pageTitle,
      pageContext: parsed.data.pageContext,
      selectionText: parsed.data.selectionText,
      question: parsed.data.question,
      history: parsed.data.messages,
      rheomodeSource,
      analytics: buildRecyclopediaLlmAnalytics({
        requestHeaders: request.headers,
        distinctId: parsed.data.analytics?.distinctId,
        sessionId: parsed.data.analytics?.sessionId,
        traceId: parsed.data.analytics?.traceId,
        pagePath: parsed.data.analytics?.pagePath,
        hasSelection,
        chatbotName: "rheomoder",
      }),
    });

    return NextResponse.json({
      answer,
      hasSelection,
    });
  } catch (error) {
    console.error("Recyclopedia rheomoder chat failed:", error);
    return NextResponse.json(
      { error: "Failed to answer question" },
      { status: 500 },
    );
  }
}
