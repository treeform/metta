import { notFound, redirect } from "next/navigation";

import { getRepo } from "@observatory/lib/repo/server";
import { policyRoute } from "@observatory/lib/routes";

export default async function PolicyVersionPage(
  props: PageProps<"/observatory/policies/versions/[policyVersionId]">,
) {
  const { policyVersionId } = await props.params;
  const repo = await getRepo();
  const pvInfo = await repo.getPolicyVersion(policyVersionId).catch(() => null);
  if (!pvInfo) {
    notFound();
  }

  redirect(
    policyRoute({
      policyName: pvInfo.name,
      version: pvInfo.version,
    }),
  );
}

export async function generateMetadata({
  params,
}: PageProps<"/observatory/policies/versions/[policyVersionId]">) {
  const { policyVersionId } = await params;
  const repo = await getRepo();
  const pvInfo = await repo.getPolicyVersion(policyVersionId);
  return {
    title: `${pvInfo.name}:v${pvInfo.version} | Softmax Dashboard`,
  };
}
