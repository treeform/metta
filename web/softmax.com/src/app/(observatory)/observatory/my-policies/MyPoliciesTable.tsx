"use client";

import { useMemo, useState } from "react";
import { StyledLink } from "@observatory/components/StyledLink";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { formatVoRShort } from "@observatory/utils/formatVoR";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";
import { buildPolicyDetailHref } from "@observatory/utils/buildPolicyDetailHref";
import { formatPolicyVersion } from "@observatory/utils/format";
import { SubmitPopover } from "@observatory/components/SubmitPopover";

type PolicyEntry = {
  policy_version_id: string;
  policy_name: string | null;
  policy_version: number | null;
  score: number | null;
  rank: number | null;
  entered_at: string;
  seasonDisplayName: string;
  seasonRef: string;
  seasonName: string;
  totalRanked: number;
};

type SortKey = "policy" | "season" | "rank" | "vor" | "submitted";

function policyDisplayName(p: PolicyEntry): string {
  return p.policy_name && p.policy_version !== null
    ? formatPolicyVersion(
        { name: p.policy_name, version: p.policy_version },
        p.policy_version_id,
      )
    : p.policy_version_id;
}

export function MyPoliciesTable({ policies }: { policies: PolicyEntry[] }) {
  const [sortKey, setSortKey] = useState<SortKey>("rank");
  const [sortDesc, setSortDesc] = useState(false);

  const sorted = useMemo(() => {
    const rows = [...policies];
    rows.sort((a, b) => {
      let cmp = 0;
      switch (sortKey) {
        case "policy":
          cmp =
            (a.policy_name ?? "").localeCompare(b.policy_name ?? "") ||
            (a.policy_version ?? 0) - (b.policy_version ?? 0);
          break;
        case "season":
          cmp = a.seasonDisplayName.localeCompare(b.seasonDisplayName);
          break;
        case "rank":
          cmp = (a.rank ?? Infinity) - (b.rank ?? Infinity);
          break;
        case "vor":
          cmp = (a.score ?? -Infinity) - (b.score ?? -Infinity);
          break;
        case "submitted":
          cmp = a.entered_at.localeCompare(b.entered_at);
          break;
      }
      return sortDesc ? -cmp : cmp;
    });
    return rows;
  }, [policies, sortKey, sortDesc]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDesc((d) => !d);
    } else {
      setSortKey(key);
      setSortDesc(key === "rank" ? false : true);
    }
  };

  return (
    <div>
      {/* Desktop table */}
      <div className="hidden md:block">
        <Table theme="ink">
          <TableHeader>
            <TH
              sorted={sortKey === "policy"}
              onSort={() => handleSort("policy")}
            >
              Policy
            </TH>
            <TH
              sorted={sortKey === "season"}
              onSort={() => handleSort("season")}
            >
              Season
            </TH>
            <TH sorted={sortKey === "rank"} onSort={() => handleSort("rank")}>
              Rank
            </TH>
            <TH sorted={sortKey === "vor"} onSort={() => handleSort("vor")}>
              VoR
            </TH>
            <TH
              sorted={sortKey === "submitted"}
              onSort={() => handleSort("submitted")}
            >
              Submitted
            </TH>
          </TableHeader>
          <TableBody>
            {sorted.map((policy) => (
              <TR key={`${policy.seasonRef}-${policy.policy_version_id}`}>
                <TD>
                  <StyledLink
                    href={buildPolicyDetailHref(policy.policy_name, {
                      version: policy.policy_version,
                    })}
                    className="font-medium"
                  >
                    {policyDisplayName(policy)}
                  </StyledLink>
                </TD>
                <TD>
                  <span className="text-foreground-muted text-xs">
                    {policy.seasonDisplayName}
                  </span>
                </TD>
                <TD>
                  {policy.rank != null ? (
                    <span>
                      #{policy.rank}
                      <span className="text-foreground-muted text-xs">
                        /{policy.totalRanked}
                      </span>
                    </span>
                  ) : (
                    <span className="text-foreground-muted font-serif text-xs italic">
                      unranked
                    </span>
                  )}
                </TD>
                <TD>
                  {policy.score != null ? (
                    <span className="font-medium">
                      {formatVoRShort(policy.score)}
                      {policy.rank != null && policy.totalRanked > 1 && (
                        <span
                          className="text-foreground-muted ml-1 text-xs font-normal"
                          title={`Top ${Math.ceil((policy.rank / policy.totalRanked) * 100)}% of ranked policies`}
                        >
                          P
                          {100 -
                            Math.ceil((policy.rank / policy.totalRanked) * 100)}
                        </span>
                      )}
                    </span>
                  ) : policy.policy_name ? (
                    <SubmitPopover
                      policyName={policy.policy_name}
                      seasonName={policy.seasonName}
                    />
                  ) : (
                    <span className="text-foreground-muted font-serif text-xs italic">
                      pending
                    </span>
                  )}
                </TD>
                <TD>
                  <span
                    className="text-foreground-muted text-xs"
                    title={formatDate(policy.entered_at)}
                  >
                    {formatRelativeTime(policy.entered_at)}
                  </span>
                </TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      </div>

      {/* Mobile cards */}
      <div className="space-y-3 md:hidden">
        {sorted.map((policy) => (
          <div
            key={`${policy.seasonRef}-${policy.policy_version_id}-mobile`}
            className="border-border-subtle border-b pb-3 last:border-b-0 last:pb-0"
          >
            <StyledLink
              href={buildPolicyDetailHref(policy.policy_name, {
                version: policy.policy_version,
              })}
              className="font-medium"
            >
              {policyDisplayName(policy)}
            </StyledLink>
            <div className="text-foreground-muted mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-sm">
              <span>{policy.seasonDisplayName}</span>
              {policy.rank != null ? (
                <span className="text-foreground font-medium">
                  #{policy.rank}
                  <span className="text-foreground-muted text-xs font-normal">
                    /{policy.totalRanked}
                  </span>
                </span>
              ) : (
                <span className="text-foreground-muted font-serif text-xs italic">
                  unranked
                </span>
              )}
              {policy.score != null ? (
                <span>
                  VoR{" "}
                  <span className="text-foreground font-medium">
                    {formatVoRShort(policy.score)}
                  </span>
                </span>
              ) : policy.policy_name ? (
                <SubmitPopover
                  policyName={policy.policy_name}
                  seasonName={policy.seasonName}
                />
              ) : (
                <span className="text-foreground-muted font-serif text-xs italic">
                  pending
                </span>
              )}
              <span title={formatDate(policy.entered_at)}>
                {formatRelativeTime(policy.entered_at)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
