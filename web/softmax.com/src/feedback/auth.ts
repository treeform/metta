import "server-only";

import { redirect } from "next/navigation";

import { auth } from "@/lib/auth";
import { type UserInfo, loadUserById } from "@/lib/user";

export type FeedbackViewer = {
  isAuthenticated: boolean;
  isSoftmaxTeamMember: boolean;
  user: UserInfo | null;
};

export async function loadFeedbackViewer(): Promise<FeedbackViewer> {
  const session = await auth();
  const userId = session?.user?.id ?? null;

  if (!userId) {
    return {
      isAuthenticated: false,
      isSoftmaxTeamMember: false,
      user: null,
    };
  }

  const user = await loadUserById(userId);
  if (!user) {
    return {
      isAuthenticated: false,
      isSoftmaxTeamMember: false,
      user: null,
    };
  }

  return {
    isAuthenticated: true,
    isSoftmaxTeamMember: user.isSoftmaxTeamMember,
    user,
  };
}

export function buildFeedbackSignInHref(relativeUrl: string): string {
  return `/sign-in?redirect_url=${encodeURIComponent(relativeUrl)}`;
}

export async function redirectUnauthenticatedFeedbackViewer(
  relativeUrl: string,
) {
  const viewer = await loadFeedbackViewer();
  if (!viewer.isAuthenticated) {
    redirect(buildFeedbackSignInHref(relativeUrl));
  }

  return viewer;
}
