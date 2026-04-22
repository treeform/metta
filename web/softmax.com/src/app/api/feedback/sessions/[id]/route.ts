import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { feedbackSessionUpdateSchema } from "@/feedback/schemas";
import {
  deleteFeedbackSession,
  loadFeedbackSession,
  updateFeedbackSession,
} from "@/feedback/service";

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const { id } = await params;
  const session = await loadFeedbackSession(id, result.viewer!.id);

  if (!session) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json({ session }, { headers: FEEDBACK_NO_STORE_HEADERS });
}

export async function PATCH(
  request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const { id } = await params;
  const session = await loadFeedbackSession(id, result.viewer!.id, {
    includeArchived: true,
  });
  if (!session) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (!session.canManage) {
    return NextResponse.json(
      { error: "Only the session creator can update this feedback session." },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const parsed = feedbackSessionUpdateSchema.safeParse(await request.json());
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Invalid request body", details: parsed.error.flatten() },
      { status: 400, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  const updatedSession = await updateFeedbackSession({
    id,
    viewerId: result.viewer!.id,
    archived: parsed.data.archived,
    name: parsed.data.name,
    lastActiveRoute: parsed.data.lastActiveRoute,
  });

  if (!updatedSession) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { session: updatedSession },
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
  const deleteResult = await deleteFeedbackSession({
    id,
    viewerId: result.viewer!.id,
  });

  if (deleteResult.kind === "not_found") {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  if (deleteResult.kind === "forbidden") {
    return NextResponse.json(
      { error: "Only the session creator can delete this feedback session." },
      { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return new NextResponse(null, {
    status: 204,
    headers: FEEDBACK_NO_STORE_HEADERS,
  });
}
