import "server-only";

import { PostHog } from "posthog-node";

import { AnalyticsEventName } from "@/lib/analytics/events";
import { POSTHOG_HOST } from "@/lib/analytics/posthog-config";
import {
  getRequestPosthogProjectKey,
  type AnalyticsRequestHeaders,
} from "@/lib/analytics/posthog-server";

type ServerAnalyticsProperties = Record<
  string,
  string | number | boolean | null | undefined
>;

type CaptureServerAnalyticsEventArgs = {
  requestHeaders?: AnalyticsRequestHeaders | null;
  distinctId: string;
  event: AnalyticsEventName;
  properties?: ServerAnalyticsProperties;
};

export async function captureServerAnalyticsEvent({
  requestHeaders,
  distinctId,
  event,
  properties,
}: CaptureServerAnalyticsEventArgs) {
  const posthog = new PostHog(getRequestPosthogProjectKey(requestHeaders), {
    host: POSTHOG_HOST,
  });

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
