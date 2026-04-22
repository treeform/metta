import { NextResponse } from "next/server";

import {
  loadFeedbackApiTeamMember,
  FEEDBACK_NO_STORE_HEADERS,
} from "@/feedback/apiAuth";
import { feedbackSessionCreateSchema } from "@/feedback/schemas";
import {
  createFeedbackSession,
  listFeedbackSessions,
} from "@/feedback/service";

export async function GET() {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const sessions = await listFeedbackSessions(result.viewer!.id, {
    includeArchived: true,
  });
  return NextResponse.json(
    { sessions },
    { headers: FEEDBACK_NO_STORE_HEADERS },
  );
}

export async function POST(request: Request) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const parsed = feedbackSessionCreateSchema.safeParse(await request.json());
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Invalid request body", details: parsed.error.flatten() },
      { status: 400, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const session = await createFeedbackSession({
    createdById: result.viewer!.id,
    name: parsed.data.name,
  });

  return NextResponse.json(
    { session },
    { status: 201, headers: FEEDBACK_NO_STORE_HEADERS },
  );
}
