"use client";

import { FormEvent, useEffect, useState } from "react";

import { Button } from "@observatory/components/Button";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { isDevMode } from "@observatory/config";
import type { RoundDetailPublic } from "@observatory/lib/api";

import { CommissionerHint } from "./components/CommissionerHint";
import { SkeletonRows } from "./components/primitives";
import { apiGet, apiPost, Field, StatusTag } from "./shared";
import type { V2ExplorerData } from "./types";
import { useV2Explorer } from "./V2ExplorerContext";

const baseSelectClassName =
  "border-[var(--border)] bg-[var(--surface)] text-[var(--foreground)] font-[inherit] box-border w-full rounded border px-2.5 py-1.5 text-[12px] focus:border-[var(--accent-strong)] focus:outline-none [color-scheme:inherit] [&_optgroup]:bg-[var(--surface)] [&_option]:bg-[var(--surface)] [&_option]:text-[var(--foreground)]";
const selectClassName = `${baseSelectClassName} appearance-none pr-8 [background-image:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 6' fill='none'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%23555555' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E\")] [background-position:right_0.75rem_center] [background-repeat:no-repeat] [background-size:0.625rem]`;
const stageInputClassName =
  "border-[var(--border)] bg-[var(--surface)] text-[var(--foreground)] font-[inherit] box-border w-full min-w-0 rounded border px-2.5 py-1.5 text-[12px] focus:border-[var(--accent-strong)] focus:outline-none [color-scheme:inherit]";
type ExecutionBackendInput = "league-default" | "dispatch" | "mock";
type League = V2ExplorerData["leagues"][number];

function leagueDefaultExecutionBackend(
  league: League | null,
  devMode: boolean,
) {
  const value = league?.commissioner_config?.default_execution_backend;
  if (value === "mock" && !devMode) return "dispatch";
  return value === "mock" || value === "dispatch" ? value : "dispatch";
}

function leagueDefaultStagesSummary(league: League | null) {
  const stages = league?.commissioner_config?.stages;
  if (!Array.isArray(stages) || stages.length === 0) return null;
  return stages
    .map((stage, index) => {
      const row =
        typeof stage === "object" && stage !== null
          ? (stage as Record<string, unknown>)
          : {};
      const label =
        typeof row.label === "string" && row.label.trim()
          ? row.label
          : `Stage ${index + 1}`;
      const episodes =
        typeof row.num_episodes === "number"
          ? `${row.num_episodes} ep${row.num_episodes === 1 ? "" : "s"}`
          : "1 ep";
      const topK = typeof row.top_k === "number" ? `, top ${row.top_k}` : "";
      return `${label} (${episodes}${topK})`;
    })
    .join(" -> ");
}

export function CollapsibleSection({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        title={label}
        className="flex items-center gap-1 rounded border border-[var(--border)] px-2 py-0.5 text-[11px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--fg)]"
      >
        <span>+</span> {label.replace("Create ", "")}
      </button>
    );
  }
  return (
    <div className="rounded border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-[11px] font-semibold text-[var(--fg-muted)] uppercase">
          {label}
        </span>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="text-[12px] text-[var(--fg-muted)] hover:text-[var(--fg)]"
        >
          Cancel
        </button>
      </div>
      {children}
    </div>
  );
}

export function RoundDetailInline({ roundId }: { roundId: string }) {
  const { setDetailView } = useV2Explorer();
  const [detail, setDetail] = useState<RoundDetailPublic | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    void apiGet<RoundDetailPublic>(`/v2/rounds/${roundId}`).then(
      (nextDetail) => {
        setDetail(nextDetail);
        setLoading(false);
      },
    );
  }, [roundId]);

  if (loading) {
    return <SkeletonRows count={3} />;
  }
  if (!detail) return null;

  return (
    <div className="space-y-4 border-t border-[var(--border)] pt-3">
      {detail.results.length > 0 && (
        <div>
          <div className="mb-1 text-[11px] font-semibold text-[var(--fg-muted)] uppercase">
            Results
          </div>
          <Table>
            <TableHeader>
              <TH>Rank</TH>
              <TH>Player</TH>
              <TH>Policy</TH>
              <TH>Score</TH>
            </TableHeader>
            <TableBody>
              {detail.results.map((result) => (
                <TR key={result.id}>
                  <TD className="font-bold">{result.rank}</TD>
                  <TD>
                    {result.player ? (
                      <button
                        type="button"
                        className="font-medium text-[var(--accent-strong)] hover:underline"
                        onClick={() =>
                          setDetailView({
                            type: "player",
                            id: result.player!.id,
                          })
                        }
                      >
                        {result.player.name}
                      </button>
                    ) : (
                      <span className="text-[var(--fg-muted)]">—</span>
                    )}
                  </TD>
                  <TD>
                    <a
                      href={`/observatory/policies/versions/${result.policy_version.id}`}
                      className="font-medium text-[var(--accent-strong)] hover:underline"
                    >
                      {result.policy_version.label}
                    </a>
                  </TD>
                  <TD>{result.score.toFixed(4)}</TD>
                </TR>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {detail.pools.length > 0 && (
        <div>
          <div className="mb-1 text-[11px] font-semibold text-[var(--fg-muted)] uppercase">
            Pools ({detail.pools.length})
          </div>
          <div className="flex flex-wrap gap-2">
            {detail.pools.map((pool) => (
              <span
                key={pool.id}
                className="rounded bg-[var(--surface-alt)] px-2 py-1 text-[11px]"
              >
                {pool.label} ({pool.pool_type}):{" "}
                <StatusTag status={pool.status} />
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

type StageInput = { label: string; numEpisodes: string; topK: string };

const DEFAULT_STAGE_LABELS = ["Play-ins", "Playoffs", "Finals"];

type StagePayload = { label: string; num_episodes: number; top_k?: number };

function buildStagesPayload(stages: StageInput[]): StagePayload[] | string {
  const payload: StagePayload[] = [];
  for (let i = 0; i < stages.length; i++) {
    const stage = stages[i];
    const label = stage.label.trim();
    if (!label) return `Stage ${i + 1}: label required`;
    const numEpisodes = Number(stage.numEpisodes);
    if (!Number.isInteger(numEpisodes) || numEpisodes < 1) {
      return `Stage ${i + 1}: num_episodes must be a positive integer`;
    }
    const out: StagePayload = { label, num_episodes: numEpisodes };
    if (stage.topK.trim() !== "") {
      const topK = Number(stage.topK);
      if (!Number.isInteger(topK) || topK < 1) {
        return `Stage ${i + 1}: top_k must be a positive integer when set`;
      }
      out.top_k = topK;
    }
    payload.push(out);
  }
  return payload;
}

export function CreateRoundForm({
  data,
  leagueId,
  divisionId,
  onDone,
}: {
  data: V2ExplorerData | null;
  leagueId?: string;
  divisionId?: string;
  onDone: () => void;
}) {
  const leagues = data?.leagues ?? [];
  const divisions = data?.divisions ?? [];
  const modEnvConfigs = data?.modEnvConfigs ?? [];

  const [roundLeagueId, setRoundLeagueId] = useState(leagueId ?? "");
  const [roundDivisionId, setRoundDivisionId] = useState(divisionId ?? "");
  const devMode = isDevMode();
  const [executionBackend, setExecutionBackend] =
    useState<ExecutionBackendInput>("league-default");
  const [stages, setStages] = useState<StageInput[]>([]);
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const filteredDivisions = divisions.filter(
    (division) => division.league.id === roundLeagueId,
  );

  const selectedLeague = leagues.find((league) => league.id === roundLeagueId);
  const defaultExecutionBackend = leagueDefaultExecutionBackend(
    selectedLeague ?? null,
    devMode,
  );
  const defaultStagesSummary = leagueDefaultStagesSummary(
    selectedLeague ?? null,
  );
  const selectedModEnvConfigs = selectedLeague
    ? selectedLeague.mod
      ? modEnvConfigs.filter((entry) => entry.mod.id === selectedLeague.mod!.id)
      : []
    : [];

  useEffect(() => {
    if (leagueId) {
      setRoundLeagueId(leagueId);
      return;
    }
    if (!roundLeagueId && leagues.length > 0) {
      setRoundLeagueId(leagues[0].id);
    }
  }, [leagueId, leagues, roundLeagueId]);

  useEffect(() => {
    setRoundDivisionId((current) => {
      if (
        divisionId &&
        filteredDivisions.some((division) => division.id === divisionId)
      ) {
        return divisionId;
      }
      if (filteredDivisions.some((division) => division.id === current)) {
        return current;
      }
      return filteredDivisions[0]?.id ?? "";
    });
  }, [divisionId, filteredDivisions]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (!roundDivisionId || !selectedLeague) return;
    const roundConfig: Record<string, unknown> = {};
    if (stages.length > 0) {
      const stagesPayload = buildStagesPayload(stages);
      if (typeof stagesPayload === "string") {
        setFormError(stagesPayload);
        return;
      }
      roundConfig.stages = stagesPayload;
    }
    setCreating(true);
    setFormError(null);
    try {
      const payload: Record<string, unknown> = {
        division_id: roundDivisionId,
        round_config: roundConfig,
      };
      if (executionBackend !== "league-default") {
        payload.execution_backend = executionBackend;
      }
      await apiPost("/v2/rounds", payload);
      onDone();
    } catch (error) {
      setFormError(error instanceof Error ? error.message : String(error));
    } finally {
      setCreating(false);
    }
  }

  return (
    <form onSubmit={(event) => void handleCreate(event)} className="space-y-3">
      {!leagueId && (
        <Field label="League">
          <select
            className={selectClassName}
            value={roundLeagueId}
            onChange={(event) => {
              setRoundLeagueId(event.target.value);
              setRoundDivisionId("");
            }}
          >
            {leagues.map((league) => (
              <option key={league.id} value={league.id}>
                {league.name}
              </option>
            ))}
          </select>
        </Field>
      )}
      {!divisionId && (
        <Field label="Division">
          <select
            className={selectClassName}
            value={roundDivisionId}
            onChange={(event) => setRoundDivisionId(event.target.value)}
          >
            <option value="">Select division</option>
            {filteredDivisions.map((division) => (
              <option key={division.id} value={division.id}>
                {division.name} (level {division.level})
              </option>
            ))}
          </select>
        </Field>
      )}
      <CommissionerHint league={selectedLeague ?? null} />

      <Field label="Mod">
        <div className="text-[12px] text-[var(--fg-muted)]">
          {selectedLeague
            ? selectedLeague.mod
              ? `${selectedLeague.mod.name} (${selectedModEnvConfigs.length} env config${selectedModEnvConfigs.length === 1 ? "" : "s"} registered)`
              : `Coworld ${selectedLeague.coworld_name ?? selectedLeague.game.name}`
            : "Select a league to view its mod."}
        </div>
      </Field>
      <Field label="Execution backend">
        <select
          className={selectClassName}
          value={executionBackend}
          onChange={(event) =>
            setExecutionBackend(event.target.value as ExecutionBackendInput)
          }
        >
          <option value="league-default">
            League default ({defaultExecutionBackend})
          </option>
          <option value="dispatch">Dispatch</option>
          {devMode && <option value="mock">Mock</option>}
        </select>
      </Field>
      <Field
        label="Stages"
        hint="Leave empty for a single-round default. Set top_k on any stage to eliminate down to that many entrants before the next stage."
      >
        {stages.length === 0 ? (
          <div className="text-[12px] text-[var(--fg-muted)]">
            {defaultStagesSummary
              ? `League default: ${defaultStagesSummary}.`
              : "League default: one arena round."}
          </div>
        ) : (
          <div className="space-y-2">
            <div className="grid grid-cols-[1.25rem_minmax(0,1fr)_6rem_6rem_1rem] items-center gap-2 px-2 text-[10px] font-semibold tracking-[0.04em] text-[var(--fg-muted)] uppercase">
              <span />
              <span>Label</span>
              <span>Episodes</span>
              <span>Top K</span>
              <span />
            </div>
            {stages.map((stage, index) => (
              <div
                key={index}
                className="grid grid-cols-[1.25rem_minmax(0,1fr)_6rem_6rem_1rem] items-center gap-2 rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2"
              >
                <span className="text-[11px] text-[var(--fg-muted)]">
                  #{index + 1}
                </span>
                <input
                  className={stageInputClassName}
                  placeholder="e.g. Play-ins"
                  value={stage.label}
                  onChange={(event) =>
                    setStages((prev) =>
                      prev.map((s, i) =>
                        i === index ? { ...s, label: event.target.value } : s,
                      ),
                    )
                  }
                />
                <input
                  className={stageInputClassName}
                  type="number"
                  min={1}
                  placeholder="3"
                  value={stage.numEpisodes}
                  onChange={(event) =>
                    setStages((prev) =>
                      prev.map((s, i) =>
                        i === index
                          ? { ...s, numEpisodes: event.target.value }
                          : s,
                      ),
                    )
                  }
                />
                <input
                  className={stageInputClassName}
                  type="number"
                  min={1}
                  placeholder="(none)"
                  value={stage.topK}
                  onChange={(event) =>
                    setStages((prev) =>
                      prev.map((s, i) =>
                        i === index ? { ...s, topK: event.target.value } : s,
                      ),
                    )
                  }
                />
                <button
                  type="button"
                  onClick={() =>
                    setStages((prev) => prev.filter((_, i) => i !== index))
                  }
                  className="text-[14px] text-[var(--fg-muted)] hover:text-[var(--fg)]"
                  aria-label={`Remove stage ${index + 1}`}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}
        <button
          type="button"
          onClick={() =>
            setStages((prev) => [
              ...prev,
              {
                label:
                  DEFAULT_STAGE_LABELS[prev.length] ??
                  `Stage ${prev.length + 1}`,
                numEpisodes: "3",
                topK: "",
              },
            ])
          }
          className="mt-2 rounded border border-[var(--border)] px-2 py-0.5 text-[11px] text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--fg)]"
        >
          + Add stage
        </button>
      </Field>
      <div className="flex items-center gap-3">
        <Button
          type="submit"
          theme="primary"
          disabled={creating || !roundDivisionId || !selectedLeague}
        >
          {creating ? "Creating..." : "Create round"}
        </Button>
        {formError && (
          <span className="text-[12px] font-[var(--font-sans)] text-[var(--breaking)]">
            {formError}
          </span>
        )}
      </div>
    </form>
  );
}
