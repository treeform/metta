/**
 * Wraps a binary command in a bash script that ships each stdout/stderr
 * line via HTTP POST to the given log URL, tagged with X-Source. An
 * optional prelude runs before the wrapped command (e.g. to materialize
 * a config file from an env var).
 */
export function wrapWithLogger(
  binCmd: string,
  logUrl: string,
  source: string,
  prelude = "",
): string {
  const preludeBlock = prelude ? `${prelude}\n` : "";
  return `
ship() { curl -ksS -X POST -H "X-Source: ${source}" --data-binary "$1" "${logUrl}" || true; }
ship "wrapper-start cmd=${binCmd}"
${preludeBlock}stdbuf -oL ${binCmd} 2>&1 | while IFS= read -r line; do ship "$line"; done
ship "wrapper-end exit=$?"
`.trim();
}
