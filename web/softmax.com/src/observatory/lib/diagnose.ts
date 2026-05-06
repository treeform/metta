export function buildEmbeddedDiagnoseUrl(
  baseUrl: string,
  runId?: string,
): string {
  const url = new URL(baseUrl);
  if (runId) {
    const basePath = url.pathname.replace(/\/$/, "");
    url.pathname = `${basePath}/${encodeURIComponent(runId)}`;
  }
  return url.toString();
}
