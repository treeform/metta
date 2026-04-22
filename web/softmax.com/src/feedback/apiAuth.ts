import "server-only";

import { NextResponse } from "next/server";

import { type UserInfo } from "@/lib/user";
import { loadFeedbackViewer } from "./auth";

export const FEEDBACK_NO_STORE_HEADERS = {
  "Cache-Control": "no-store, max-age=0",
};

type FeedbackApiViewerResult = {
  response: NextResponse | null;
  viewer: UserInfo | null;
};

export async function loadAuthenticatedFeedbackApiViewer(): Promise<FeedbackApiViewerResult> {
  const viewer = await loadFeedbackViewer();
  if (!viewer.user) {
    return {
      response: NextResponse.json(
        { error: "Unauthorized" },
        { status: 401, headers: FEEDBACK_NO_STORE_HEADERS },
      ),
      viewer: null,
    };
  }

  return { response: null, viewer: viewer.user };
}

export async function loadFeedbackApiTeamMember(): Promise<FeedbackApiViewerResult> {
  const result = await loadAuthenticatedFeedbackApiViewer();
  if (result.response || !result.viewer) {
    return result;
  }

  if (!result.viewer.isSoftmaxTeamMember) {
    return {
      response: NextResponse.json(
        { error: "Feedback is restricted to Softmax team members." },
        { status: 403, headers: FEEDBACK_NO_STORE_HEADERS },
      ),
      viewer: null,
    };
  }

  return result;
}
