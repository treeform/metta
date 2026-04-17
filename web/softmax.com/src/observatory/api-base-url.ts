const DEFAULT_OBSERVATORY_API_URL =
  "https://api.observatory.softmax-research.net";

export function getObservatoryApiBaseUrl(): string {
  const configured = process.env.OBSERVATORY_API_URL?.trim();
  return configured || DEFAULT_OBSERVATORY_API_URL;
}
