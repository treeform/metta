import "server-only";

import { getPosthogProjectKey } from "@/lib/analytics/posthog-config";

type AnalyticsRequestHeaders = {
  get(name: string): string | null;
};

function getRequestHost(requestHeaders?: AnalyticsRequestHeaders | null) {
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

function getRequestPosthogProjectKey(
  requestHeaders?: AnalyticsRequestHeaders | null,
) {
  return getPosthogProjectKey(getRequestHost(requestHeaders));
}

export { getRequestPosthogProjectKey };
export type { AnalyticsRequestHeaders };
