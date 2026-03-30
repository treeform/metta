export const ANALYTICS_SOURCES = {
  accountPage: "account_page",
  api: "api",
  cliLoginPage: "cli_login_page",
  footer: "footer",
  homepage: "homepage",
  jobsPage: "jobs_page",
  observatoryNavbar: "observatory_navbar",
} as const;

export type AnalyticsSource =
  (typeof ANALYTICS_SOURCES)[keyof typeof ANALYTICS_SOURCES];
