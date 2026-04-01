import posthog from "posthog-js";

import {
  POSTHOG_BROWSER_API_HOST,
  POSTHOG_PROJECT_KEY,
  POSTHOG_UI_HOST,
} from "@/lib/analytics/posthog-config";

posthog.init(POSTHOG_PROJECT_KEY, {
  api_host: POSTHOG_BROWSER_API_HOST,
  capture_pageview: "history_change",
  capture_pageleave: true,
  defaults: "2026-01-30",
  opt_in_site_apps: true,
  person_profiles: "identified_only",
  ui_host: POSTHOG_UI_HOST,
  loaded(client) {
    if (process.env.NODE_ENV === "development") {
      client.debug();
    }
  },
});
