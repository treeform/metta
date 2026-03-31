import { NextResponse } from "next/server";
import { z } from "zod";

import { getNote, getNoteSource } from "@/app/(main)/recyclopedia/utils";

const nullableAnalyticsStringSchema = z
  .string()
  .trim()
  .min(1)
  .max(400)
  .nullable();
const nullableRequestStringSchema = z.string().trim().min(1).nullable();

export const recyclopediaAnalyticsSchema = z.object({
  distinctId: nullableAnalyticsStringSchema,
  sessionId: nullableAnalyticsStringSchema,
  traceId: nullableAnalyticsStringSchema,
  pagePath: nullableAnalyticsStringSchema,
});

export const recyclopediaChatMessageSchema = z.object({
  role: z.enum(["user", "assistant"]),
  content: z.string().trim().min(1).max(12000),
});

export const recyclopediaChatRequestSchema = z
  .object({
    slug: nullableRequestStringSchema.default(null),
    question: z.string().trim().min(1).max(4000),
    messages: z.array(recyclopediaChatMessageSchema).max(40).default([]),
    pageTitle: nullableRequestStringSchema.default(null),
    pageContext: nullableRequestStringSchema.default(null),
    selectionText: z.string().trim().min(1).max(12000).nullable().default(null),
    analytics: recyclopediaAnalyticsSchema,
  })
  .refine(
    (value) =>
      value.slug !== null ||
      (value.pageTitle !== null && value.pageContext !== null),
    {
      message: "Provide either slug or explicit page context",
      path: ["slug"],
    },
  );

export async function resolveRecyclopediaPageContext({
  slug,
  pageTitle,
  pageContext,
}: {
  slug: string | null;
  pageTitle: string | null;
  pageContext: string | null;
}) {
  if (slug !== null) {
    const [note, source] = await Promise.all([
      getNote(slug),
      getNoteSource(slug),
    ]);

    return {
      slug,
      title: note.frontmatter.title,
      text: source,
    };
  }

  if (!pageTitle || !pageContext) {
    throw new Error("Missing page context");
  }

  return {
    slug: null,
    title: pageTitle,
    text: pageContext,
  };
}

export async function parseRecyclopediaRouteRequest<T>(
  request: Request,
  schema: z.ZodType<T>,
) {
  let body: unknown;

  try {
    body = await request.json();
  } catch {
    return {
      success: false as const,
      response: NextResponse.json(
        { error: "Invalid JSON body" },
        { status: 400 },
      ),
    };
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    return {
      success: false as const,
      response: NextResponse.json(
        {
          error: "Invalid input",
          details: parsed.error.flatten(),
        },
        { status: 400 },
      ),
    };
  }

  return {
    success: true as const,
    data: parsed.data,
  };
}
