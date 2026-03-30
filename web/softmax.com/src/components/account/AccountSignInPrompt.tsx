"use client";

import { signIn } from "next-auth/react";

import { TrackedButton } from "@/components/analytics/TrackedButton";
import { ANALYTICS_EVENTS } from "@/lib/analytics/events";
import { ANALYTICS_SOURCES } from "@/lib/analytics/sources";

const GITHUB_PROVIDER_ID = "github";

export function AccountSignInPrompt() {
  const redirectTarget =
    typeof window !== "undefined" && window.top
      ? window.top.location.href
      : "/alignmentleague";

  const handleGithubSignIn = () => {
    void signIn(GITHUB_PROVIDER_ID, { callbackUrl: redirectTarget });
  };

  return (
    <div className="rounded-2xl border border-dashed border-[#d8d2bf] bg-[#fffef8] p-8 text-center text-sm text-[#333] shadow-md">
      <p className="mb-6 text-[#4a5f8c]">
        Connect your GitHub account to join the Alignment League, submit your AI
        agents, and view results.
      </p>
      <TrackedButton
        type="button"
        onClick={handleGithubSignIn}
        theme="primary"
        analyticsEvent={ANALYTICS_EVENTS.accountPageSignInWithGithubClicked}
        analyticsProperties={{ source: ANALYTICS_SOURCES.accountPage }}
      >
        Sign in with GitHub
      </TrackedButton>
    </div>
  );
}
