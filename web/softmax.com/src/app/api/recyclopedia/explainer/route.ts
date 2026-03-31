import { NextResponse } from "next/server";

import {
  parseRecyclopediaRouteRequest,
  recyclopediaChatRequestSchema,
  resolveRecyclopediaPageContext,
} from "@/lib/recyclopedia/parseApiRequest";
import { buildAnalyticsIfComplete } from "@/lib/recyclopedia/buildAnalytics";
import { answerExplainerQuestion } from "@/lib/recyclopedia/explainer";

export async function POST(request: Request) {
  const parsed = await parseRecyclopediaRouteRequest(
    request,
    recyclopediaChatRequestSchema,
  );
  if (!parsed.success) {
    return parsed.response;
  }

  try {
    const hasSelection = Boolean(parsed.data.selectionText);
    const pageContext = await resolveRecyclopediaPageContext(parsed.data);

    const answer = await answerExplainerQuestion({
      pageTitle: pageContext.title,
      pageContext: pageContext.text,
      selectionText: parsed.data.selectionText,
      question: parsed.data.question,
      history: parsed.data.messages,
      analytics: buildAnalyticsIfComplete({
        distinctId: parsed.data.analytics.distinctId,
        sessionId: parsed.data.analytics.sessionId,
        traceId: parsed.data.analytics.traceId,
        pagePath: parsed.data.analytics.pagePath,
        hasSelection,
        chatbotName: "explainer",
      }),
    });

    return NextResponse.json({
      slug: pageContext.slug,
      answer,
      hasSelection,
    });
  } catch (error) {
    console.error("Recyclopedia explainer chat failed:", error);
    return NextResponse.json(
      { error: "Failed to answer question" },
      { status: 500 },
    );
  }
}
