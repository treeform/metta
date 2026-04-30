import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { feedbackTextEditUpdateSchema } from "@/feedback/schemas";
import {
  deleteFeedbackTextEdit,
  updateFeedbackTextEdit,
} from "@/feedback/service";

export async function PATCH(
  request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const parsed = feedbackTextEditUpdateSchema.safeParse(await request.json());
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Invalid request body", details: parsed.error.flatten() },
      { status: 400, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const { id } = await params;
  const textEdit = await updateFeedbackTextEdit({
    id,
    viewerId: result.viewer!.id,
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
    afterText: parsed.data.afterText,
  });

  if (textEdit.kind === "not_found") {
    return NextResponse.json(
      { error: "Feedback text edit not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (textEdit.kind === "forbidden") {
    return NextResponse.json(
      { error: "You can only update your own text edits." },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { textEdit: textEdit.value },
    { headers: FEEDBACK_NO_STORE_HEADERS },
  );
}

export async function DELETE(
  _request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const { id } = await params;
  const deleteResult = await deleteFeedbackTextEdit({
    id,
    viewerId: result.viewer!.id,
  });

  if (deleteResult.kind === "not_found") {
    return NextResponse.json(
      { error: "Feedback text edit not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (deleteResult.kind === "forbidden") {
    return NextResponse.json(
      {
        error:
          "You can only delete your own text edits unless you created this session.",
      },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return new NextResponse(null, {
    status: 204,
    headers: FEEDBACK_NO_STORE_HEADERS,
  });
}
