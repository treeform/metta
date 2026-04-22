import { NextRequest, NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { feedbackPageQuerySchema } from "@/feedback/schemas";
import { loadFeedbackPageData, loadFeedbackSession } from "@/feedback/service";

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const { id } = await params;
  const parsed = feedbackPageQuerySchema.safeParse({
    pageRoute: request.nextUrl.searchParams.get("pageRoute"),
  });

  if (!parsed.success) {
    return NextResponse.json(
      { error: "Invalid pageRoute", details: parsed.error.flatten() },
      { status: 400, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const session = await loadFeedbackSession(id, result.viewer!.id);
  if (!session) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const page = await loadFeedbackPageData({
    sessionId: id,
    viewerId: result.viewer!.id,
    pageRoute: parsed.data.pageRoute,
  });

  if (!page) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json({ page }, { headers: FEEDBACK_NO_STORE_HEADERS });
}
