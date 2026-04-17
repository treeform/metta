import { myPoliciesRoute, policyRoute } from "@observatory/lib/routes";

export function buildPolicyDetailHref(
  policyName: string | null | undefined,
  params: { version?: number | null },
) {
  return policyName
    ? policyRoute({
        policyName,
        version: params.version,
      })
    : myPoliciesRoute();
}
