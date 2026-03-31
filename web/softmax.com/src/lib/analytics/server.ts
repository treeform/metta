import "server-only";

import { PostHog } from "posthog-node";

import { AnalyticsEventName } from "@/lib/analytics/events";
import {
  POSTHOG_HOST,
  POSTHOG_PROJECT_KEY,
} from "@/lib/analytics/posthog-config";

type ServerAnalyticsProperties = Record<
  string,
  string | number | boolean | null | undefined
>;

type CaptureServerAnalyticsEventArgs = {
  distinctId: string;
  event: AnalyticsEventName;
  properties?: ServerAnalyticsProperties;
};

export async function captureServerAnalyticsEvent({
  distinctId,
  event,
  properties,
}: CaptureServerAnalyticsEventArgs) {
  const posthog = new PostHog(POSTHOG_PROJECT_KEY, { host: POSTHOG_HOST });

  try {
    posthog.capture({
      distinctId,
      event,
      properties,
    });

    await posthog.shutdown();
  } catch (error) {
    console.error("Failed to capture server analytics event", {
      event,
      distinctId,
      error,
    });
  }
}
