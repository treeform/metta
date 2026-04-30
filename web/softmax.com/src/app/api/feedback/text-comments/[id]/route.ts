import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { feedbackTextCommentUpdateSchema } from "@/feedback/schemas";
import {
  deleteFeedbackTextComment,
  updateFeedbackTextComment,
} from "@/feedback/service";

export async function PATCH(
  request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const parsed = feedbackTextCommentUpdateSchema.safeParse(
    await request.json(),
  );
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Invalid request body", details: parsed.error.flatten() },
      { status: 400, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const { id } = await params;
  const textComment = await updateFeedbackTextComment({
    id,
    viewerId: result.viewer!.id,
    body: parsed.data.body,
  });

  if (textComment.kind === "not_found") {
    return NextResponse.json(
      { error: "Feedback text comment not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (textComment.kind === "forbidden") {
    return NextResponse.json(
      { error: "You can only update your own text comments." },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { textComment: textComment.value },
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
  const deleteResult = await deleteFeedbackTextComment({
    id,
    viewerId: result.viewer!.id,
  });

  if (deleteResult.kind === "not_found") {
    return NextResponse.json(
      { error: "Feedback text comment not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (deleteResult.kind === "forbidden") {
    return NextResponse.json(
      {
        error:
          "You can only delete your own text comments unless you created this session.",
      },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return new NextResponse(null, {
    status: 204,
    headers: FEEDBACK_NO_STORE_HEADERS,
  });
}
