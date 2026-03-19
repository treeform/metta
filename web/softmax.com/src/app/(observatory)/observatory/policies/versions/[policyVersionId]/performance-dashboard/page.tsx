import { redirect } from "next/navigation";

import { profileRoute } from "@observatory/lib/routes";

export default async function PerformanceDashboardPage(
  props: PageProps<"/observatory/policies/versions/[policyVersionId]">,
) {
  const { policyVersionId } = await props.params;
  redirect(profileRoute({ policyVersionId, tab: "performance" }));
}
