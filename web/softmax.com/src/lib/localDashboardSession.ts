import "server-only";

import { getObservatoryApiBaseUrl } from "@/observatory/api-base-url";

export const LOCAL_DASHBOARD_SESSION_TTL_MS = 30 * 24 * 60 * 60 * 1000;

const DEFAULT_LOCAL_DASHBOARD_EMAIL = "local-dev-user@example.com";
const LOCAL_FETCH_SITES = new Set(["same-origin", "same-site", "none"]);
const LOCAL_HOSTNAMES = new Set(["localhost", "127.0.0.1", "::1", "[::1]"]);

export function isLocalUrl(rawUrl: string | undefined): boolean {
  if (!rawUrl || !URL.canParse(rawUrl)) {
    return false;
  }

  return LOCAL_HOSTNAMES.has(new URL(rawUrl).hostname);
}

export function isLocalDashboardSessionEnabled(): boolean {
  if (
    process.env.NODE_ENV !== "development" ||
    process.env.SOFTMAX_LOCAL_DASHBOARD_SESSION === "false"
  ) {
    return false;
  }

  const siteUrl = process.env.SITE_URL ?? process.env.NEXTAUTH_URL;
  return (
    (!siteUrl || isLocalUrl(siteUrl)) && isLocalUrl(getObservatoryApiBaseUrl())
  );
}

export function allowLocalDashboardSessionForRequest(
  request: Request,
): boolean {
  if (!isLocalDashboardSessionEnabled() || !isLocalUrl(request.url)) {
    return false;
  }

  const origin = request.headers.get("origin");
  if (origin) {
    return isLocalUrl(origin);
  }

  return LOCAL_FETCH_SITES.has(request.headers.get("sec-fetch-site") ?? "");
}

export function getLocalDashboardUserSeed() {
  const email =
    process.env.SOFTMAX_LOCAL_DASHBOARD_USER_EMAIL?.trim() ||
    DEFAULT_LOCAL_DASHBOARD_EMAIL;

  return {
    id: process.env.SOFTMAX_LOCAL_DASHBOARD_USER_ID?.trim() || email,
    email,
    name: process.env.SOFTMAX_LOCAL_DASHBOARD_USER_NAME?.trim() || email,
  };
}
