export type ProfileTab =
  | "overview"
  | "capabilities"
  | "coordination"
  | "performance"
  | "pantheon";

type ProfilePathArgs = {
  policyVersionId?: string | null;
  tab?: ProfileTab | null;
};

const PROFILE_TABS: ProfileTab[] = [
  "overview",
  "capabilities",
  "coordination",
  "performance",
  "pantheon",
];

function normalizeProfileTab(
  value: string | null | undefined,
): ProfileTab | undefined {
  if (typeof value !== "string") return undefined;
  const trimmed = value.trim().toLowerCase();
  return PROFILE_TABS.includes(trimmed as ProfileTab)
    ? (trimmed as ProfileTab)
    : undefined;
}

function normalizePolicyVersionId(
  value: string | null | undefined,
): string | undefined {
  if (typeof value !== "string") return undefined;
  const trimmed = value.trim();
  return trimmed || undefined;
}

export function buildEmbeddedProfileUrl(
  baseUrl: string,
  { policyVersionId, tab }: ProfilePathArgs = {},
): string {
  const url = new URL(baseUrl);

  const normalizedPolicyVersionId = normalizePolicyVersionId(policyVersionId);
  if (normalizedPolicyVersionId) {
    url.searchParams.set("policyVersionId", normalizedPolicyVersionId);
  }

  const normalizedTab = normalizeProfileTab(tab);
  if (normalizedTab) {
    url.searchParams.set("tab", normalizedTab);
  }

  return url.toString();
}

export function parseProfileTab(
  value: string | null | undefined,
): ProfileTab | undefined {
  return normalizeProfileTab(value);
}
