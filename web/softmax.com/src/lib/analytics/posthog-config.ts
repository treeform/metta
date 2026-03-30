const PROD_POSTHOG_KEY = "phc_vSYLEQf5IvCTrWgSCkH4KVv1f64UNUOQLqlaxecUW8r";
const NON_PROD_POSTHOG_KEY = "phc_EsNIhrP5PjuTQxFcmyr2PohaPoVFZnKAIbSdOQCW1vC";

export const POSTHOG_HOST = "https://us.i.posthog.com";

function normalizeHostname(hostname: string | null | undefined) {
  if (!hostname) {
    return null;
  }

  const firstHost = hostname.split(",")[0]?.trim().toLowerCase();
  if (!firstHost) {
    return null;
  }

  if (firstHost.startsWith("[")) {
    const closingBracketIndex = firstHost.indexOf("]");
    return closingBracketIndex === -1
      ? firstHost
      : firstHost.slice(1, closingBracketIndex);
  }

  return firstHost.split(":")[0] ?? firstHost;
}

function isProductionHostname(hostname: string | null | undefined) {
  return normalizeHostname(hostname) === "softmax.com";
}

export function getPosthogProjectKey(hostname: string | null | undefined) {
  return isProductionHostname(hostname)
    ? PROD_POSTHOG_KEY
    : NON_PROD_POSTHOG_KEY;
}
