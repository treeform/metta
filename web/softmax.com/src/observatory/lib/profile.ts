export const PROFILE_TABS = [
  "overview",
  "capabilities",
  "coordination",
  "performance",
  "pantheon",
] as const;

export type ProfileTab = (typeof PROFILE_TABS)[number];

type ProfilePathArgs = {
  policyVersionId?: string;
  tab?: ProfileTab;
};

export function buildEmbeddedProfileUrl(
  baseUrl: string,
  { policyVersionId, tab }: ProfilePathArgs = {},
): string {
  const url = new URL(baseUrl);

  if (policyVersionId) {
    url.searchParams.set("policyVersionId", policyVersionId);
  }

  if (tab) {
    url.searchParams.set("tab", tab);
  }

  return url.toString();
}
