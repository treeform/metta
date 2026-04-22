import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { feedbackTextCommentCreateSchema } from "@/feedback/schemas";
import {
  createFeedbackTextComment,
  loadFeedbackSession,
} from "@/feedback/service";

export async function POST(request: Request) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const parsed = feedbackTextCommentCreateSchema.safeParse(
    await request.json(),
  );
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Invalid request body", details: parsed.error.flatten() },
      { status: 400, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const session = await loadFeedbackSession(
    parsed.data.sessionId,
    result.viewer!.id,
  );
  if (!session) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (!session.canManage) {
    return NextResponse.json(
      {
        error: "Only the session creator can add text selection comments.",
      },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const textComment = await createFeedbackTextComment({
    viewerId: result.viewer!.id,
    authorId: result.viewer!.id,
    sessionId: parsed.data.sessionId,
    pageRoute: parsed.data.pageRoute,
    pageUrl: parsed.data.pageUrl,
    anchorSelector: parsed.data.anchorSelector,
    selectedText: parsed.data.selectedText,
    quotePrefix: parsed.data.quotePrefix,
    quoteSuffix: parsed.data.quoteSuffix,
    startOffset: parsed.data.startOffset,
    endOffset: parsed.data.endOffset,
    rectX: parsed.data.rectX,
    rectY: parsed.data.rectY,
    rectWidth: parsed.data.rectWidth,
    rectHeight: parsed.data.rectHeight,
    viewportWidth: parsed.data.viewportWidth,
    viewportHeight: parsed.data.viewportHeight,
    body: parsed.data.body,
  });

  if (!textComment) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { textComment },
    { status: 201, headers: FEEDBACK_NO_STORE_HEADERS },
  );
}
