const DEFAULT_REDIRECT_URL = "/observatory";

export function resolveRedirectUrl(
  value: string | string[] | undefined,
): string {
  const candidate = Array.isArray(value) ? value[0] : value;
  if (typeof candidate !== "string") {
    return DEFAULT_REDIRECT_URL;
  }

  const trimmed = candidate.trim();
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.includes("\\")
  ) {
    return DEFAULT_REDIRECT_URL;
  }

  return trimmed;
}
