import { redirect } from "next/navigation";

import { profileRoute } from "@observatory/lib/routes";

type PolicyDashboardSearchParams = {
  policyVersionId?: string | string[];
  tab?: string | string[];
};

export default async function PolicyDashboardPage(props: {
  searchParams: Promise<PolicyDashboardSearchParams>;
}) {
  const searchParams = await props.searchParams;
  const policyVersionId =
    typeof searchParams.policyVersionId === "string"
      ? searchParams.policyVersionId
      : null;
  const tab = typeof searchParams.tab === "string" ? searchParams.tab : null;
  redirect(profileRoute({ policyVersionId, tab }));
}
