import "server-only";

import { PostHog } from "posthog-node";

import { AnalyticsEventName } from "@/lib/analytics/events";
import {
  POSTHOG_HOST,
  POSTHOG_PROJECT_KEY,
} from "@/lib/analytics/posthog-config";

export async function captureServerAnalyticsEvent({
  distinctId,
  event,
  properties,
}: {
  distinctId: string;
  event: AnalyticsEventName;
  properties?: Record<string, string | number | boolean | null | undefined>;
}) {
  const posthog = new PostHog(POSTHOG_PROJECT_KEY, { host: POSTHOG_HOST });

  try {
    posthog.capture({
      distinctId,
      event,
      properties,
    });
  } catch (error) {
    console.error("Failed to capture server analytics event", {
      event,
      distinctId,
      error,
    });
  } finally {
    try {
      await posthog.shutdown();
    } catch (shutdownError) {
      console.error(
        "Failed to shut down PostHog after server analytics capture",
        {
          event,
          distinctId,
          shutdownError,
        },
      );
    }
  }
}
