/** Build a contextual `cogames upload` CLI command string. */
export function buildSubmitCommand(
  policyName?: string,
  seasonName?: string,
): string {
  const name = policyName
    ? `"${policyName.replace(/["$`\\]/g, "\\$&")}"`
    : '"$USER.my-policy"';
  const parts = [
    "cogames upload",
    '--policy "class=your.PolicyClass"',
    `--name ${name}`,
  ];
  if (seasonName)
    parts.push(`--season "${seasonName.replace(/["$`\\]/g, "\\$&")}"`);
  return parts.join(" ");
}
