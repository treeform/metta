import "server-only";

import { AnalyticsEventName } from "@/lib/analytics/events";
import { createServerPostHogClient } from "@/lib/analytics/node-client";

export async function captureServerAnalyticsEvent({
  distinctId,
  event,
  properties,
}: {
  distinctId: string;
  event: AnalyticsEventName;
  properties?: Record<string, string | number | boolean | null | undefined>;
}) {
  const posthog = createServerPostHogClient();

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
