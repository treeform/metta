/** Format a VoR score with sign prefix — 2 decimal places for detail views. */
export function formatVoR(score: number): string {
  return score >= 0 ? `+${score.toFixed(2)}` : score.toFixed(2);
}

/** Format a VoR score with sign prefix — 1 decimal place for summary views. */
export function formatVoRShort(score: number): string {
  return score >= 0 ? `+${score.toFixed(1)}` : score.toFixed(1);
}
