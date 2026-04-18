"use client";

import { useMemo, useState } from "react";

import { Button } from "@observatory/components/Button";
import type {
  LeaguePublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { useMyOverview } from "../hooks/useMyOverview";
import { apiPost } from "../shared";

type Step = 1 | 2 | 3;

export function SubmissionWizard({
  leagues,
  onSubmitted,
}: {
  leagues: LeaguePublic[];
  onSubmitted?: () => void;
}) {
  const myState = useMyOverview();

  const [step, setStep] = useState<Step>(1);
  const [leagueId, setLeagueId] = useState<string | null>(null);
  const [policyVersionId, setPolicyVersionId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const players = myState.data?.players ?? [];
  const policyVersions = myState.data?.policyVersions ?? [];

  const defaultPlayer = useMemo(
    () => players.find((p) => p.is_default) ?? players[0] ?? null,
    [players],
  );
  const selectedLeague = useMemo(
    () => leagues.find((l) => l.id === leagueId) ?? null,
    [leagues, leagueId],
  );
  const selectedPolicy = useMemo(
    () =>
      policyVersions.find((p) => p.policy_version_id === policyVersionId) ??
      null,
    [policyVersions, policyVersionId],
  );

  const canAdvance =
    (step === 1 && leagueId) || (step === 2 && policyVersionId);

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
            setStep(1);
            setLeagueId(null);
            setPolicyVersionId(null);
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
    <div className="space-y-6">
      <ol className="flex gap-6 border-b border-[var(--border-subtle)] pb-3 text-[11px] tracking-[0.1em] uppercase">
        {[
          [1, "League"],
          [2, "Policy"],
          [3, "Confirm"],
        ].map(([n, label]) => (
          <li
            key={n}
            className={
              step === n
                ? "font-semibold text-[var(--accent-strong)]"
                : "text-[var(--fg-muted)]"
            }
          >
            {n}. {label}
          </li>
        ))}
      </ol>

      {step === 1 && (
        <Step1League
          leagues={leagues}
          value={leagueId}
          onChange={setLeagueId}
        />
      )}
      {step === 2 && (
        <Step2Policy
          policyVersions={policyVersions}
          value={policyVersionId}
          onChange={setPolicyVersionId}
        />
      )}
      {step === 3 && (
        <Step3Confirm
          league={selectedLeague}
          policy={selectedPolicy}
          defaultPlayer={defaultPlayer}
        />
      )}

      {error ? <div className="text-sm text-[#b36e4e]">{error}</div> : null}

      <div className="flex justify-between">
        <Button
          theme="tertiary"
          onClick={() => setStep((s) => Math.max(1, s - 1) as Step)}
          disabled={step === 1 || submitting}
        >
          Back
        </Button>
        {step < 3 ? (
          <Button
            theme="primary"
            onClick={() => setStep((s) => (s + 1) as Step)}
            disabled={!canAdvance}
          >
            Next
          </Button>
        ) : (
          <Button theme="primary" onClick={handleSubmit} disabled={submitting}>
            {submitting ? "Submitting…" : "Submit"}
          </Button>
        )}
      </div>
    </div>
  );
}

function Step1League({
  leagues,
  value,
  onChange,
}: {
  leagues: LeaguePublic[];
  value: string | null;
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
    <div className="space-y-2">
      <div className="text-sm text-[var(--fg-muted)]">
        Pick the league you&apos;re submitting to.
      </div>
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
    </div>
  );
}

function Step2Policy({
  policyVersions,
  value,
  onChange,
}: {
  policyVersions: V2PolicyVersionRow[];
  value: string | null;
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
    <div className="space-y-2">
      <div className="text-sm text-[var(--fg-muted)]">
        Pick which version of your policy to submit.
      </div>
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
              {p.player_name ? `bound to ${p.player_name}` : "unbound"} ·
              created {new Date(p.created_at).toLocaleDateString()}
            </div>
          </label>
        ))}
      </div>
    </div>
  );
}

function Step3Confirm({
  league,
  policy,
  defaultPlayer,
}: {
  league: LeaguePublic | null;
  policy: V2PolicyVersionRow | null;
  defaultPlayer: PlayerResponse | null;
}) {
  const submittingAs =
    policy?.player_name ?? defaultPlayer?.name ?? "your default player";
  return (
    <div className="space-y-2 text-sm">
      <Row label="League">{league?.name ?? "—"}</Row>
      <Row label="Policy">
        {policy ? `${policy.policy_name}:v${policy.version}` : "—"}
      </Row>
      <Row label="Player">{submittingAs}</Row>
      {policy && !policy.player_id ? (
        <div className="mt-2 rounded border border-[rgba(217,119,6,0.3)] bg-[rgba(217,119,6,0.08)] px-3 py-2 text-[#8f5b3f]">
          This policy isn&apos;t bound to a player yet. Submitting will bind it
          to {submittingAs}. You can rename your player in the You tab.
        </div>
      ) : null}
    </div>
  );
}

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex gap-3">
      <div className="w-24 text-[11px] tracking-[0.06em] text-[var(--fg-muted)] uppercase">
        {label}
      </div>
      <div className="font-semibold">{children}</div>
    </div>
  );
}
