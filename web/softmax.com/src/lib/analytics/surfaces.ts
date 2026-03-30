export const ANALYTICS_SURFACES = {
  mainSite: "main_site",
  observatory: "observatory",
} as const;

export type AnalyticsSurface =
  (typeof ANALYTICS_SURFACES)[keyof typeof ANALYTICS_SURFACES];
