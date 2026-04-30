import { NextResponse } from "next/server";

import {
  FEEDBACK_NO_STORE_HEADERS,
  loadFeedbackApiTeamMember,
} from "@/feedback/apiAuth";
import { loadFeedbackSessionExportData } from "@/feedback/service";

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const result = await loadFeedbackApiTeamMember();
  if (result.response) {
    return result.response;
  }

  const { id } = await params;
  const sessionExport = await loadFeedbackSessionExportData({
    sessionId: id,
    viewerId: result.viewer!.id,
  });

  if (!sessionExport) {
    return NextResponse.json(
      { error: "Feedback session not found" },
      { status: 404, headers: FEEDBACK_NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(
    { sessionExport },
    { headers: FEEDBACK_NO_STORE_HEADERS },
  );
}
