"use client";

import { useMemo, useState } from "react";

import { Button } from "@observatory/components/Button";
import type {
  LeaguePublic,
  LeagueSubmissionPublic,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { useMyOverview } from "../hooks/useMyOverview";
import { apiPost } from "../shared";

export function SubmissionWizard({
  leagues,
  onSubmitted,
}: {
  leagues: LeaguePublic[];
  onSubmitted?: () => void;
}) {
  const myState = useMyOverview();

  const [leagueId, setLeagueId] = useState<string>("");
  const [policyVersionId, setPolicyVersionId] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const players = myState.data?.players ?? [];
  const policyVersions = myState.data?.policyVersions ?? [];

  const defaultPlayer = useMemo(
    () => players.find((p) => p.is_default) ?? players[0] ?? null,
    [players],
  );
  const selectedPolicy = useMemo(
    () =>
      policyVersions.find((p) => p.policy_version_id === policyVersionId) ??
      null,
    [policyVersions, policyVersionId],
  );

  const submittingAs =
    selectedPolicy?.player_name ?? defaultPlayer?.name ?? "your default player";

  const canSubmit = !!leagueId && !!policyVersionId && !submitting;

  const handleSubmit = async () => {
    if (!leagueId || !policyVersionId) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiPost<LeagueSubmissionPublic>("/v2/league-submissions", {
        league_id: leagueId,
        policy_version_id: policyVersionId,
      });
      setDone(true);
      onSubmitted?.();
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
    } finally {
      setSubmitting(false);
    }
  };

  if (done) {
    return (
      <div className="space-y-3">
        <div className="rounded border border-[rgba(110,128,80,0.3)] bg-[rgba(110,128,80,0.1)] px-3 py-2 text-sm text-[#6e8050]">
          Submitted. Your policy is now pending placement.
        </div>
        <Button
          theme="secondary"
          onClick={() => {
            setDone(false);
            setLeagueId("");
            setPolicyVersionId("");
            myState.refresh();
          }}
        >
          Submit another
        </Button>
      </div>
    );
  }

  if (myState.loading) {
    return <div className="text-sm text-[var(--fg-muted)]">Loading…</div>;
  }
  if (myState.error) {
    return (
      <div className="rounded border border-[rgba(179,110,78,0.3)] bg-[rgba(179,110,78,0.08)] px-3 py-2 text-sm text-[#b36e4e]">
        {myState.error.message}
      </div>
    );
  }

  return (
    <form
      className="max-w-2xl space-y-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSubmit) void handleSubmit();
      }}
    >
      <Field label="League">
        <LeagueOptions
          leagues={leagues}
          value={leagueId}
          onChange={setLeagueId}
        />
      </Field>

      <Field label="Policy">
        <PolicyOptions
          policyVersions={policyVersions}
          value={policyVersionId}
          onChange={setPolicyVersionId}
        />
      </Field>

      <Field label="Player">
        <div className="text-sm">
          <span className="font-semibold">{submittingAs}</span>
          {selectedPolicy && !selectedPolicy.player_id ? (
            <span className="ml-2 text-[12px] text-[var(--fg-muted)] italic">
              policy will be bound to this player on submit
            </span>
          ) : null}
        </div>
      </Field>

      {error ? <div className="text-sm text-[#b36e4e]">{error}</div> : null}

      <div>
        <Button theme="primary" type="submit" disabled={!canSubmit}>
          {submitting ? "Submitting…" : "Submit"}
        </Button>
      </div>
    </form>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-2">
      <div className="text-[11px] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
        {label}
      </div>
      {children}
    </div>
  );
}

function LeagueOptions({
  leagues,
  value,
  onChange,
}: {
  leagues: LeaguePublic[];
  value: string;
  onChange: (id: string) => void;
}) {
  if (leagues.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No leagues available.
      </div>
    );
  }
  return (
    <div className="grid gap-2">
      {leagues.map((l) => (
        <label
          key={l.id}
          className={`cursor-pointer rounded border px-3 py-2 ${
            value === l.id
              ? "border-[var(--accent-strong)] bg-[var(--accent-soft)]"
              : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--border-strong)]"
          }`}
        >
          <input
            type="radio"
            className="sr-only"
            name="league"
            value={l.id}
            checked={value === l.id}
            onChange={() => onChange(l.id)}
          />
          <div className="font-semibold">{l.name}</div>
          <div className="text-[11px] tracking-[0.06em] text-[var(--fg-muted)] uppercase">
            {l.game?.name ?? "—"} · {l.mod?.name ?? "—"}
          </div>
        </label>
      ))}
    </div>
  );
}

function PolicyOptions({
  policyVersions,
  value,
  onChange,
}: {
  policyVersions: V2PolicyVersionRow[];
  value: string;
  onChange: (id: string) => void;
}) {
  if (policyVersions.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        You don&apos;t have any policy versions yet. Upload a policy via the
        CLI, then come back.
      </div>
    );
  }
  return (
    <div className="grid gap-2">
      {policyVersions.map((p) => (
        <label
          key={p.policy_version_id}
          className={`cursor-pointer rounded border px-3 py-2 ${
            value === p.policy_version_id
              ? "border-[var(--accent-strong)] bg-[var(--accent-soft)]"
              : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--border-strong)]"
          }`}
        >
          <input
            type="radio"
            className="sr-only"
            name="policy"
            value={p.policy_version_id}
            checked={value === p.policy_version_id}
            onChange={() => onChange(p.policy_version_id)}
          />
          <div className="font-semibold">
            {p.policy_name}:v{p.version}
          </div>
          <div className="text-[11px] tracking-[0.06em] text-[var(--fg-muted)] uppercase">
            {p.player_name ? `bound to ${p.player_name}` : "unbound"} · created{" "}
            {new Date(p.created_at).toLocaleDateString()}
          </div>
        </label>
      ))}
    </div>
  );
}
