import type { PoliciesResponse, PolicyRow } from "@observatory/lib/api";

export const RECENT_POLICIES_PAGE_SIZE = 50;

type PoliciesRepo = {
  getPolicies(params?: {
    name_exact?: string;
    name_fuzzy?: string;
    mine?: boolean;
    limit?: number;
    offset?: number;
    sort?: "created_at" | "latest_version_created_at";
  }): Promise<PoliciesResponse>;
};

export async function loadLatestPoliciesPage(
  repo: PoliciesRepo,
  params: {
    pageSize?: number;
    offset?: number;
  } = {},
): Promise<{
  entries: PolicyRow[];
  nextOffset: number;
  hasMoreRemote: boolean;
}> {
  const pageSize = params.pageSize ?? RECENT_POLICIES_PAGE_SIZE;
  const offset = params.offset ?? 0;
  const response = await repo.getPolicies({
    mine: true,
    limit: pageSize,
    offset,
    sort: "latest_version_created_at",
  });
  const nextOffset = offset + response.entries.length;

  return {
    entries: response.entries,
    nextOffset,
    hasMoreRemote: nextOffset < response.total_count,
  };
}
