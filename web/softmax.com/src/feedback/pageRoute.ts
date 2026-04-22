const FEEDBACK_ROUTE_ORIGIN = "https://softmax.com";

export const FEEDBACK_QUERY_PARAM = "feedback";

function toFeedbackUrl(input: string | URL): URL {
  return input instanceof URL
    ? new URL(input.toString())
    : new URL(input, FEEDBACK_ROUTE_ORIGIN);
}

function sortQueryEntries(
  [keyA, valueA]: [string, string],
  [keyB, valueB]: [string, string],
) {
  if (keyA === keyB) {
    return valueA.localeCompare(valueB);
  }

  return keyA.localeCompare(keyB);
}

function normalizeFeedbackSearchParams(searchParams: URLSearchParams): string {
  const normalized = new URLSearchParams();
  const entries = Array.from(searchParams.entries()).filter(
    ([key]) => key !== FEEDBACK_QUERY_PARAM,
  );

  for (const [key, value] of entries.sort(sortQueryEntries)) {
    normalized.append(key, value);
  }

  return normalized.toString();
}

export function buildFeedbackPageRoute(input: string | URL): string {
  const url = toFeedbackUrl(input);
  const search = normalizeFeedbackSearchParams(url.searchParams);

  return `${url.pathname}${search ? `?${search}` : ""}`;
}

export function buildFeedbackHref(route: string, sessionId: string): string {
  const url = toFeedbackUrl(route);
  url.search = normalizeFeedbackSearchParams(url.searchParams);
  url.searchParams.set(FEEDBACK_QUERY_PARAM, sessionId);

  return `${url.pathname}${url.search}`;
}

export function buildFeedbackRelativeUrl(input: string | URL): string {
  const url = toFeedbackUrl(input);
  url.search = normalizeFeedbackSearchParams(url.searchParams);
  return `${url.pathname}${url.search}`;
}
