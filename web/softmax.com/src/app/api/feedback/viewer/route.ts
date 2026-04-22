import { NextResponse } from "next/server";

import { loadFeedbackViewer } from "@/feedback/auth";
import { FEEDBACK_NO_STORE_HEADERS } from "@/feedback/apiAuth";
import type { FeedbackViewerStatus } from "@/feedback/types";

export async function GET() {
  const viewer = await loadFeedbackViewer();

  const response: FeedbackViewerStatus = {
    isAuthenticated: viewer.isAuthenticated,
    isSoftmaxTeamMember: viewer.isSoftmaxTeamMember,
    user: viewer.user
      ? {
          id: viewer.user.id,
          name: viewer.user.name,
          email: viewer.user.email,
        }
      : null,
  };

  return NextResponse.json(response, { headers: FEEDBACK_NO_STORE_HEADERS });
}
