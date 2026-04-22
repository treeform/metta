import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { feedbackTextEditCreateSchema } from "@/feedback/schemas";
import {
  createFeedbackTextEdit,
  loadFeedbackSession,
} from "@/feedback/service";

export async function POST(request: Request) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const parsed = feedbackTextEditCreateSchema.safeParse(await request.json());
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
      { error: "Only the session creator can add text edits." },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const textEdit = await createFeedbackTextEdit({
    viewerId: result.viewer!.id,
    authorId: result.viewer!.id,
    sessionId: parsed.data.sessionId,
    pageRoute: parsed.data.pageRoute,
    pageUrl: parsed.data.pageUrl,
    selector: parsed.data.selector,
    targetText: parsed.data.targetText,
    rectX: parsed.data.rectX,
    rectY: parsed.data.rectY,
    rectWidth: parsed.data.rectWidth,
    rectHeight: parsed.data.rectHeight,
    viewportWidth: parsed.data.viewportWidth,
    viewportHeight: parsed.data.viewportHeight,
    beforeText: parsed.data.beforeText,
    afterText: parsed.data.afterText,
  });

  if (!textEdit) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { textEdit },
    { status: 201, headers: FEEDBACK_NO_STORE_HEADERS },
  );
}
