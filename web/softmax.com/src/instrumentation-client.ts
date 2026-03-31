import posthog from "posthog-js";

import {
  getPosthogProjectKey,
  POSTHOG_HOST,
} from "@/lib/analytics/posthog-config";

const posthogKey =
  typeof window === "undefined"
    ? getPosthogProjectKey(null)
    : getPosthogProjectKey(window.location.hostname);

posthog.init(posthogKey, {
  api_host: POSTHOG_HOST,
  capture_pageview: "history_change",
  capture_pageleave: true,
  defaults: "2026-01-30",
  opt_in_site_apps: true,
  person_profiles: "identified_only",
  loaded(client) {
    if (process.env.NODE_ENV === "development") {
      client.debug();
    }
  },
});
