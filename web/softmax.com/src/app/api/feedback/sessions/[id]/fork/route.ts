import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { forkFeedbackSession, loadFeedbackSession } from "@/feedback/service";

export async function POST(
  _request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const { id } = await params;
  const sourceSession = await loadFeedbackSession(id, result.viewer!.id);
  if (!sourceSession) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const session = await forkFeedbackSession({
    id,
    viewerId: result.viewer!.id,
  });

  if (!session) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { session },
    { status: 201, headers: FEEDBACK_NO_STORE_HEADERS },
  );
}
