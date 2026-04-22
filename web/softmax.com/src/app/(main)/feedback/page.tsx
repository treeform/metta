import { FeedbackDashboard } from "@/feedback/FeedbackDashboard";
import { ForbiddenPage } from "@/feedback/ForbiddenPage";
import { redirectUnauthenticatedFeedbackViewer } from "@/feedback/auth";
import { listFeedbackSessions } from "@/feedback/service";

export const metadata = {
  title: "Softmax — Feedback",
  description: "Internal feedback sessions for Softmax pages.",
};

export default async function FeedbackPage() {
  const viewer = await redirectUnauthenticatedFeedbackViewer("/feedback");

  if (!viewer.user || !viewer.isSoftmaxTeamMember) {
    return <ForbiddenPage />;
  }

  const sessions = await listFeedbackSessions(viewer.user.id, {
    includeArchived: true,
  });

  return <FeedbackDashboard initialSessions={sessions} />;
}
