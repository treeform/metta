export const POSTHOG_PROJECT_KEY =
  "phc_EsNIhrP5PjuTQxFcmyr2PohaPoVFZnKAIbSdOQCW1vC";

// Server-side analytics uses PostHog's ingest host directly.
export const POSTHOG_HOST = "https://us.i.posthog.com";
// Browser analytics goes through our managed reverse proxy.
export const POSTHOG_BROWSER_API_HOST = "https://z.softmax.com";
// UI links should still point at the real PostHog app.
export const POSTHOG_UI_HOST = "https://us.posthog.com";
