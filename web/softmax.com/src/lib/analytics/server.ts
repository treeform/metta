import "server-only";

import { PostHog } from "posthog-node";

import { AnalyticsEventName } from "@/lib/analytics/events";
import {
  getPosthogProjectKey,
  POSTHOG_HOST,
} from "@/lib/analytics/posthog-config";

type ServerAnalyticsProperties = Record<
  string,
  string | number | boolean | null | undefined
>;

type AnalyticsRequestHeaders = {
  get(name: string): string | null;
};

type CaptureServerAnalyticsEventArgs = {
  requestHeaders?: AnalyticsRequestHeaders | null;
  distinctId: string;
  event: AnalyticsEventName;
  properties?: ServerAnalyticsProperties;
};

function getServerAnalyticsHost(
  requestHeaders?: AnalyticsRequestHeaders | null,
) {
  return (
    requestHeaders?.get("x-forwarded-host") ??
    requestHeaders?.get("host") ??
    new URL(
      process.env.NEXTAUTH_URL ??
        process.env.SITE_URL ??
        "http://localhost:3002",
    ).host
  );
}

export async function captureServerAnalyticsEvent({
  requestHeaders,
  distinctId,
  event,
  properties,
}: CaptureServerAnalyticsEventArgs) {
  const posthog = new PostHog(
    getPosthogProjectKey(getServerAnalyticsHost(requestHeaders)),
    {
      host: POSTHOG_HOST,
    },
  );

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
