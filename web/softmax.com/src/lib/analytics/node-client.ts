import "server-only";

import { PostHog } from "posthog-node";

import {
  POSTHOG_HOST,
  POSTHOG_PROJECT_KEY,
} from "@/lib/analytics/posthog-config";

export function createServerPostHogClient() {
  return new PostHog(POSTHOG_PROJECT_KEY, {
    host: POSTHOG_HOST,
    // These helpers create a short-lived client per request, so disable batching.
    flushAt: 1,
    flushInterval: 0,
  });
}
