"use client";

import clsx from "clsx";
import { FormEvent, useMemo, useState } from "react";

import { Button } from "@observatory/components/Button";
import { PolicyVersionPickerModal } from "@observatory/components/PolicyVersionPickerModal";
import type { PolicyVersionRow } from "@observatory/lib/api";

import { EpisodeCard } from "../components/EpisodeCard";
import { apiPost, Field, SectionHeader } from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

type StatusFilter = "all" | "running" | "completed" | "failed";

function humanize(raw: string): string {
  return raw.replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function percentile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0;
  const idx = (p / 100) * (sorted.length - 1);
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  if (lo === hi) return sorted[lo];
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
}

type EnvSummary = {
  key: string;
  modName: string;
  modId: string;
  count: number;
  running: number;
  completed: number;
  failed: number;
  p25: number;
  p50: number;
  p75: number;
  hasScores: boolean;
};

function RequestExperienceForm({ onSubmitted }: { onSubmitted: () => void }) {
  const { data } = useV2Explorer();
  const [open, setOpen] = useState(false);
  const [modId, setModId] = useState("");
  const [policyVersions, setPolicyVersions] = useState<PolicyVersionRow[]>([]);
  const [numEpisodes, setNumEpisodes] = useState(1);
  const [seed, setSeed] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [pickerValue, setPickerValue] = useState<PolicyVersionRow | null>(null);

  const numAgents = useMemo(() => {
    if (!modId) return null;
    const mec = data.modEnvConfigs.find((c) => c.mod.id === modId);
    return mec
      ? (data.envConfigs.find((e) => e.id === mec.env_config.id)?.num_agents ??
          null)
      : null;
  }, [modId, data.modEnvConfigs, data.envConfigs]);

  function addPolicyVersion(pv: PolicyVersionRow | null) {
    setPickerValue(null);
    if (!pv) return;
    if (policyVersions.some((existing) => existing.id === pv.id)) return;
    setPolicyVersions((prev) => [...prev, pv]);
  }

  function removePolicyVersion(id: string) {
    setPolicyVersions((prev) => prev.filter((pv) => pv.id !== id));
  }

  const needsAssignments = policyVersions.length > 1 && numAgents == null;

  function buildAssignments(): number[] | undefined {
    if (policyVersions.length <= 1) return undefined;
    if (numAgents == null) return undefined;
    const n = numAgents;
    const k = policyVersions.length;
    return Array.from({ length: n }, (_, i) => i % k);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!modId || policyVersions.length === 0) return;
    setSubmitting(true);
    setFormError(null);
    setSuccess(null);

    const body: Record<string, unknown> = {
      mod_id: modId,
      policy_version_ids: policyVersions.map((pv) => pv.id),
      num_episodes: numEpisodes,
    };
    const agentAssignments = buildAssignments();
    if (agentAssignments) body.assignments = agentAssignments;
    if (seed.trim()) body.requested_seed = parseInt(seed, 10);

    await apiPost("/v2/episode-requests", body)
      .then(() => {
        setSuccess(
          `Requested ${numEpisodes} episode${numEpisodes > 1 ? "s" : ""}`,
        );
        setPolicyVersions([]);
        setModId("");
        setNumEpisodes(1);
        setSeed("");
        onSubmitted();
      })
      .catch((err: unknown) => {
        setFormError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        setSubmitting(false);
      });
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => {
          setOpen(true);
          setSuccess(null);
        }}
        className="rounded-[4px] border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-[13px] font-semibold text-[var(--ink)] transition-colors hover:border-[var(--border-strong)]"
      >
        + Request Experience
      </button>
    );
  }

  return (
    <div className="rounded-[4px] border border-[var(--border)] bg-[var(--surface)] p-5">
      <SectionHeader>Request Experience</SectionHeader>
      <form onSubmit={(e) => void handleSubmit(e)} className="mt-3 space-y-4">
        <Field label="Mod">
          <select
            value={modId}
            onChange={(e) => setModId(e.target.value)}
            className="w-full rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[13px] focus:border-[var(--accent-strong)] focus:outline-none"
          >
            <option value="">Select a mod...</option>
            {data.mods.map((mod) => (
              <option key={mod.id} value={mod.id}>
                {mod.name}
              </option>
            ))}
          </select>
        </Field>

        <Field
          label="Policy Versions"
          hint="Add one or more policies to test against each other."
        >
          <PolicyVersionPickerModal
            instanceId="xp-request"
            value={pickerValue}
            onChange={addPolicyVersion}
            placeholder="Search and add policies..."
          />
          {policyVersions.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {policyVersions.map((pv) => (
                <span
                  key={pv.id}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1 text-[11px] text-[var(--ink)]"
                >
                  <span style={{ fontFamily: "var(--font-mono)" }}>
                    {pv.name}:v{pv.version}
                  </span>
                  <button
                    type="button"
                    onClick={() => removePolicyVersion(pv.id)}
                    className="text-[var(--fg-muted)] hover:text-[var(--err)]"
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          )}
          {policyVersions.length > 1 && numAgents != null && (
            <p className="mt-1 text-[11px] text-[var(--fg-muted)]">
              {numAgents} agents distributed evenly across{" "}
              {policyVersions.length} policies (
              {Math.floor(numAgents / policyVersions.length)} each
              {numAgents % policyVersions.length > 0
                ? `, +1 for first ${numAgents % policyVersions.length}`
                : ""}
              )
            </p>
          )}
        </Field>

        <div className="flex gap-4">
          <Field label="Num Episodes">
            <input
              type="number"
              min={1}
              max={100}
              value={numEpisodes}
              onChange={(e) =>
                setNumEpisodes(parseInt(e.target.value, 10) || 1)
              }
              className="w-24 rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[13px] focus:border-[var(--accent-strong)] focus:outline-none"
            />
          </Field>
          <Field label="Seed" hint="Optional">
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
              placeholder="Random"
              className="w-32 rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-[13px] focus:border-[var(--accent-strong)] focus:outline-none"
            />
          </Field>
        </div>

        <div className="flex items-center gap-3">
          <Button
            type="submit"
            disabled={
              !modId ||
              policyVersions.length === 0 ||
              needsAssignments ||
              submitting
            }
          >
            {submitting ? "Submitting..." : "Request"}
          </Button>
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="text-[12px] text-[var(--fg-muted)] hover:text-[var(--fg)]"
          >
            Cancel
          </button>
          {needsAssignments && (
            <span className="text-[12px] text-[var(--warn,#c59a00)]">
              Select a mod to assign agents across multiple policies.
            </span>
          )}
          {formError && (
            <span className="text-[12px] text-[var(--err)]">{formError}</span>
          )}
          {success && (
            <span className="text-[12px] text-[var(--ok)]">{success}</span>
          )}
        </div>
      </form>
    </div>
  );
}

export function EpisodeRequestsList() {
  const { data, refreshData } = useV2Explorer();
  const [selectedEnv, setSelectedEnv] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  const envSummaries = useMemo(() => {
    const grouped = new Map<string, typeof data.episodeRequests>();
    for (const ep of data.episodeRequests) {
      const key = ep.mod_id;
      const list = grouped.get(key) ?? [];
      list.push(ep);
      grouped.set(key, list);
    }

    const summaries: EnvSummary[] = [];
    for (const [key, eps] of grouped) {
      const first = eps[0];
      const allScores = eps
        .flatMap((ep) => ep.scores.map((s) => s.score))
        .sort((a, b) => a - b);

      summaries.push({
        key,
        modName: first.mod_name,
        modId: first.mod_id,
        count: eps.length,
        running: eps.filter((e) => e.status === "running").length,
        completed: eps.filter((e) => e.status === "completed").length,
        failed: eps.filter((e) => e.status === "failed").length,
        p25: percentile(allScores, 25),
        p50: percentile(allScores, 50),
        p75: percentile(allScores, 75),
        hasScores: allScores.length > 0,
      });
    }

    return summaries.sort((a, b) => b.count - a.count);
  }, [data.episodeRequests]);

  const filteredEpisodes = useMemo(() => {
    let eps = data.episodeRequests;
    if (selectedEnv) {
      eps = eps.filter((ep) => ep.mod_id === selectedEnv);
    }
    if (statusFilter !== "all") {
      eps = eps.filter((ep) => ep.status === statusFilter);
    }
    return eps;
  }, [data.episodeRequests, selectedEnv, statusFilter]);

  const STATUS_PILLS: { key: StatusFilter; label: string }[] = [
    { key: "all", label: "All" },
    { key: "running", label: "Running" },
    { key: "completed", label: "Completed" },
    { key: "failed", label: "Failed" },
  ];

  const selectedSummary = selectedEnv
    ? envSummaries.find((s) => s.key === selectedEnv)
    : null;

  return (
    <div className="space-y-5">
      <RequestExperienceForm onSubmitted={() => void refreshData()} />

      {envSummaries.length > 1 && (
        <div className="space-y-2">
          <SectionHeader>Environments Tested</SectionHeader>
          <div
            className="grid gap-2"
            style={{
              gridTemplateColumns: `repeat(${Math.min(envSummaries.length, 3)}, 1fr)`,
            }}
          >
            {envSummaries.map((env) => {
              const isSelected = selectedEnv === env.key;
              return (
                <button
                  key={env.key}
                  type="button"
                  onClick={() => setSelectedEnv(isSelected ? null : env.key)}
                  className={clsx(
                    "rounded-[4px] border bg-[var(--surface)] px-3 py-2.5 text-left transition-colors focus-visible:outline-none",
                    isSelected
                      ? "border-l-2 border-[var(--border)] border-l-[var(--accent-strong)]"
                      : "border-[var(--border)] hover:border-[var(--border-strong)]",
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="truncate text-[13px] font-semibold text-[var(--ink)]">
                      {humanize(env.modName)}
                    </div>
                    <span className="shrink-0 text-[11px] text-[var(--fg-muted)] tabular-nums">
                      {env.count} ep{env.count === 1 ? "" : "s"}
                    </span>
                  </div>
                  {env.hasScores && (
                    <div className="mt-1.5 flex gap-3 text-[11px] text-[var(--fg-muted)] tabular-nums">
                      <span>
                        p25{" "}
                        <span className="text-[var(--ink)]">
                          {env.p25.toFixed(2)}
                        </span>
                      </span>
                      <span>
                        p50{" "}
                        <span className="font-semibold text-[var(--ink)]">
                          {env.p50.toFixed(2)}
                        </span>
                      </span>
                      <span>
                        p75{" "}
                        <span className="text-[var(--ink)]">
                          {env.p75.toFixed(2)}
                        </span>
                      </span>
                    </div>
                  )}
                  <div className="mt-1 flex gap-2 text-[10px]">
                    {env.completed > 0 && (
                      <span className="text-[var(--ok)]">
                        {env.completed} done
                      </span>
                    )}
                    {env.running > 0 && (
                      <span className="text-[var(--info)]">
                        {env.running} running
                      </span>
                    )}
                    {env.failed > 0 && (
                      <span className="text-[var(--err)]">
                        {env.failed} failed
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="flex items-center gap-2">
        {STATUS_PILLS.map((pill) => (
          <button
            key={pill.key}
            type="button"
            onClick={() => setStatusFilter(pill.key)}
            className={clsx(
              "rounded-full px-3 py-1 text-[11px] font-medium transition-colors",
              statusFilter === pill.key
                ? "bg-[var(--ink)] text-[var(--bg)]"
                : "bg-[var(--surface-alt)] text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
          >
            {pill.label}
          </button>
        ))}
        {(selectedEnv || statusFilter !== "all") && (
          <button
            type="button"
            onClick={() => {
              setSelectedEnv(null);
              setStatusFilter("all");
            }}
            className="ml-auto text-[11px] text-[var(--fg-muted)] hover:text-[var(--fg)]"
          >
            Clear filters
          </button>
        )}
      </div>

      {selectedSummary && (
        <div className="text-[12px] text-[var(--fg-muted)]">
          Showing {filteredEpisodes.length} episode
          {filteredEpisodes.length === 1 ? "" : "s"} in{" "}
          <span className="font-semibold text-[var(--ink)]">
            {humanize(selectedSummary.modName)}
          </span>
        </div>
      )}

      {filteredEpisodes.length === 0 ? (
        <div className="rounded-[4px] border border-[var(--border)] bg-[var(--surface)] px-5 py-8 text-center text-[13px] text-[var(--text-muted)] italic">
          {data.episodeRequests.length === 0
            ? "No episodes yet. Request an experience above to get started."
            : "No episodes match the current filters."}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredEpisodes.map((ep) => (
            <EpisodeCard key={ep.id} ep={ep} showCreated />
          ))}
        </div>
      )}
    </div>
  );
}
