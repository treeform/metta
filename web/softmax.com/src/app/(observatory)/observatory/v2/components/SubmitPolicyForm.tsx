"use client";

import clsx from "clsx";
import { FormEvent, use, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { PolicyVersionPickerModal } from "@observatory/components/PolicyVersionPickerModal";
import type { PolicyVersionRow } from "@observatory/lib/api";

import { apiPost, SectionHeader } from "../shared";

export function SubmitPolicyForm({
  leagueId,
  onDone,
  title = "Submit Policy",
  variant = "panel",
  instanceId = "league-submit",
}: {
  leagueId: string;
  onDone: () => void;
  title?: string;
  variant?: "panel" | "inline";
  instanceId?: string;
}) {
  const { isSoftmaxTeamMember } = use(AppContext);
  const [selectedVersion, setSelectedVersion] =
    useState<PolicyVersionRow | null>(null);
  const [includeOtherUserPolicies, setIncludeOtherUserPolicies] =
    useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!selectedVersion) return;
    setSubmitting(true);
    setFormError(null);
    setSuccess(null);
    try {
      await apiPost("/v2/league-submissions", {
        league_id: leagueId,
        policy_version_id: selectedVersion.id,
      });
      setSuccess("Submitted successfully");
      setSelectedVersion(null);
      onDone();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className={clsx(
        variant === "panel" &&
          "rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5",
      )}
    >
      <SectionHeader>{title}</SectionHeader>
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className={clsx(variant === "panel" ? "space-y-3" : "space-y-2")}
      >
        <PolicyVersionPickerModal
          instanceId={instanceId}
          value={selectedVersion}
          onChange={setSelectedVersion}
          placeholder="Search policies..."
          mineOnly={!includeOtherUserPolicies}
        />
        {isSoftmaxTeamMember ? (
          <label className="flex items-center gap-2 text-[12px] text-[var(--fg-muted)]">
            <input
              type="checkbox"
              checked={includeOtherUserPolicies}
              onChange={(event) => {
                setIncludeOtherUserPolicies(event.target.checked);
                setSelectedVersion(null);
                setFormError(null);
                setSuccess(null);
              }}
              className="h-3.5 w-3.5 accent-[var(--accent-strong)]"
            />
            <span>Search policies uploaded by other users</span>
          </label>
        ) : null}
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={!selectedVersion || submitting}>
            {submitting ? "Submitting..." : "Submit to League"}
          </Button>
          {formError && (
            <span className="text-[12px] font-[var(--font-sans)] text-[var(--breaking)]">
              {formError}
            </span>
          )}
          {success && (
            <span className="text-[12px] font-[var(--font-sans)] text-[var(--streak)]">
              {success}
            </span>
          )}
        </div>
      </form>
    </div>
  );
}
