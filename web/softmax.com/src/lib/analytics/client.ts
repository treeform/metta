"use client";

import { signOut } from "next-auth/react";
import posthog from "posthog-js";

import { AnalyticsEventName } from "@/lib/analytics/events";

export function captureAnalyticsEvent(
  event: AnalyticsEventName,
  properties?: Record<string, string | number | boolean | null | undefined>,
) {
  posthog.capture(event, properties);
}

export function identifyAnalyticsUser(userId: string, email?: string | null) {
  posthog.identify(userId, email ? { email } : undefined);
}

export function registerAnalyticsProperties(
  properties: Record<string, string | number | boolean | null | undefined>,
) {
  posthog.register(properties);
}

export function unregisterAnalyticsProperties(propertyKeys: string[]) {
  for (const propertyKey of propertyKeys) {
    posthog.unregister(propertyKey);
  }
}

export function resetAnalyticsUser() {
  posthog.reset();
}

export function performTrackedSignOut({
  event,
  properties,
  callbackUrl,
}: {
  event: AnalyticsEventName;
  properties?: Record<string, string | number | boolean | null | undefined>;
  callbackUrl?: string;
}) {
  captureAnalyticsEvent(event, properties);
  resetAnalyticsUser();
  void signOut(callbackUrl ? { callbackUrl } : undefined);
}
