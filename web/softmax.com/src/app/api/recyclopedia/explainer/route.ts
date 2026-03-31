import { NextResponse } from "next/server";
import { z } from "zod";

import { getNote, getNoteSource } from "@/app/(main)/recyclopedia/utils";
import {
  parseRecyclopediaRouteRequest,
  recyclopediaAnalyticsSchema,
  recyclopediaChatMessageSchema,
} from "@/lib/recyclopedia/api";
import { buildRecyclopediaLlmAnalytics } from "@/lib/recyclopedia/analytics";
import { answerRecyclopediaQuestion } from "@/lib/recyclopedia/chat";

const requestSchema = z
  .object({
    slug: z.string().trim().min(1).optional(),
    question: z.string().trim().min(1).max(4000),
    messages: z.array(recyclopediaChatMessageSchema).max(40).default([]),
    pageTitle: z.string().trim().min(1).optional(),
    pageContext: z.string().trim().min(1).optional(),
    selectionText: z.string().trim().min(1).max(12000).optional(),
    analytics: recyclopediaAnalyticsSchema,
  })
  .refine(
    (value) => !!value.slug || (!!value.pageTitle && !!value.pageContext),
    {
      message: "Provide either slug or explicit page context",
      path: ["slug"],
    },
  );

export async function POST(request: Request) {
  const parsed = await parseRecyclopediaRouteRequest(request, requestSchema);
  if (!parsed.success) {
    return parsed.response;
  }

  try {
    const hasSelection = Boolean(parsed.data.selectionText);
    const slug = parsed.data.slug;
    const pageContext = slug
      ? await (async () => {
          const [note, source] = await Promise.all([
            getNote(slug),
            getNoteSource(slug),
          ]);

          return {
            slug,
            title: note.frontmatter.title,
            text: source,
          };
        })()
      : (() => {
          const { pageTitle, pageContext } = parsed.data;

          if (!pageTitle || !pageContext) {
            throw new Error("Missing page context");
          }

          return {
            slug: null,
            title: pageTitle,
            text: pageContext,
          };
        })();

    const answer = await answerRecyclopediaQuestion({
      title: pageContext.title,
      source: parsed.data.selectionText
        ? [
            `Current page title: ${pageContext.title}`,
            "",
            "Current page context:",
            pageContext.text,
            "",
            "Current text selection:",
            parsed.data.selectionText,
          ].join("\n")
        : pageContext.text,
      question: parsed.data.question,
      history: parsed.data.messages,
      analytics: buildRecyclopediaLlmAnalytics({
        requestHeaders: request.headers,
        distinctId: parsed.data.analytics?.distinctId,
        sessionId: parsed.data.analytics?.sessionId,
        traceId: parsed.data.analytics?.traceId,
        pagePath: parsed.data.analytics?.pagePath,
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
