import { redirect } from "next/navigation";

import { PROFILE_TABS, type ProfileTab } from "@observatory/lib/profile";
import { profileRoute } from "@observatory/lib/routes";

type PolicyDashboardSearchParams = {
  policyVersionId?: string | string[];
  tab?: string | string[];
};

export default async function PolicyDashboardPage(props: {
  searchParams: Promise<PolicyDashboardSearchParams>;
}) {
  const searchParams = await props.searchParams;
  const rawPolicyVersionId = searchParams.policyVersionId;
  const policyVersionId =
    typeof rawPolicyVersionId === "string" ? rawPolicyVersionId.trim() : "";
  const rawTab = searchParams.tab;
  const normalizedTab =
    typeof rawTab === "string" ? rawTab.trim().toLowerCase() : "";
  const tab = PROFILE_TABS.includes(normalizedTab as ProfileTab)
    ? (normalizedTab as ProfileTab)
    : undefined;
  redirect(
    profileRoute({ policyVersionId: policyVersionId || undefined, tab }),
  );
}
