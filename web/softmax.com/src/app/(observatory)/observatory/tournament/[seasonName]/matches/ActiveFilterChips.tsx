"use client";

import { useMatchFilter } from "./hooks";

export function ActiveFilterChips({
  activePolicyVersionIds,
  defaultPolicyVersionIds,
  policyNameById,
}: {
  activePolicyVersionIds: string[];
  defaultPolicyVersionIds?: string[];
  policyNameById: Map<string, string>;
}) {
  const [, setMatchFilter] = useMatchFilter();

  if (activePolicyVersionIds.length === 0) return null;

  const isDefaultFilter =
    defaultPolicyVersionIds &&
    activePolicyVersionIds.length === defaultPolicyVersionIds.length &&
    activePolicyVersionIds.every((id) => defaultPolicyVersionIds.includes(id));

  const removePolicy = (idToRemove: string) => {
    const remaining = activePolicyVersionIds.filter((id) => id !== idToRemove);
    if (remaining.length > 0) {
      setMatchFilter((f) => ({
        ...f,
        policy_version_ids: remaining,
        match_page: 0,
      }));
    } else {
      // All removed — show all matches
      setMatchFilter((f) => ({
        ...f,
        policy_version_ids: [],
        player_filter: "all",
        match_page: 0,
      }));
    }
  };

  const showAll = () => {
    setMatchFilter((f) => ({
      ...f,
      policy_version_ids: [],
      player_filter: "all",
      match_page: 0,
    }));
  };

  return (
    <div className="mb-3 flex flex-wrap items-center gap-1.5">
      <span className="text-foreground-muted text-xs">
        {isDefaultFilter ? "Showing your matches" : "Filtered to"}:
      </span>
      {activePolicyVersionIds.map((id) => (
        <span
          key={id}
          className="bg-ink-navy/10 text-ink-navy inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium"
        >
          {policyNameById.get(id) ?? id.slice(0, 8)}
          <button
            type="button"
            onClick={() => removePolicy(id)}
            className="hover:text-ink-terracotta ml-0.5 transition-colors"
            aria-label={`Remove ${policyNameById.get(id) ?? id} filter`}
          >
            &times;
          </button>
        </span>
      ))}
      <button
        type="button"
        onClick={showAll}
        className="text-foreground-muted hover:text-foreground text-xs underline decoration-dotted underline-offset-2 transition-colors"
      >
        Show all
      </button>
    </div>
  );
}
