import { NextResponse } from "next/server";
import { z } from "zod";

import { getNote, getNoteSource } from "@/app/(main)/recyclopedia/utils";
import {
  answerRecyclopediaQuestion,
  BEDROCK_MODEL_IDS,
} from "@/lib/recyclopedia/llm";

const requestSchema = z
  .object({
    slug: z.string().trim().min(1).optional(),
    question: z.string().trim().min(1).max(4000),
    pageTitle: z.string().trim().min(1).optional(),
    pageContext: z.string().trim().min(1).optional(),
    selectionText: z.string().trim().min(1).max(12000).optional(),
  })
  .refine(
    (value) => !!value.slug || (!!value.pageTitle && !!value.pageContext),
    {
      message: "Provide either slug or explicit page context",
      path: ["slug"],
    },
  );

export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  const parsed = requestSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json(
      {
        error: "Invalid input",
        details: parsed.error.flatten(),
      },
      { status: 400 },
    );
  }

  try {
    const modelId = BEDROCK_MODEL_IDS.haiku;
    let pageContext:
      | { slug: string; title: string; text: string }
      | { slug: null; title: string; text: string };

    if (parsed.data.slug) {
      const [note, source] = await Promise.all([
        getNote(parsed.data.slug),
        getNoteSource(parsed.data.slug),
      ]);
      pageContext = {
        slug: parsed.data.slug,
        title: note.frontmatter.title,
        text: source,
      };
    } else {
      pageContext = {
        slug: null,
        title: parsed.data.pageTitle!,
        text: parsed.data.pageContext!,
      };
    }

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
      modelId,
    });

    return NextResponse.json({
      slug: pageContext.slug,
      answer,
      selectionUsed: Boolean(parsed.data.selectionText),
      model: modelId,
    });
  } catch (error) {
    console.error("Recyclopedia Bedrock chat failed:", error);
    return NextResponse.json(
      {
        error:
          error instanceof Error ? error.message : "Failed to answer question",
      },
      { status: 500 },
    );
  }
}
