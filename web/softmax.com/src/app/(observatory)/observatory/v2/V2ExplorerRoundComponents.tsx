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
import type { RoundDetailPublic } from "@observatory/lib/api";

import { CommissionerHint } from "./components/CommissionerHint";
import { apiGet, apiPost, Field, StatusTag } from "./shared";
import type { V2ExplorerData } from "./types";

const baseSelectClassName =
  "border-[var(--border)] bg-[var(--surface)] text-[var(--foreground)] font-[inherit] box-border w-full rounded border px-2.5 py-1.5 text-[12px] focus:border-[var(--accent-strong)] focus:outline-none [color-scheme:light] [&_optgroup]:bg-[var(--surface)] [&_option]:bg-[var(--surface)] [&_option]:text-[var(--foreground)]";
const selectClassName = `${baseSelectClassName} appearance-none pr-8 [background-image:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 6' fill='none'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%23555555' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E\")] [background-position:right_0.75rem_center] [background-repeat:no-repeat] [background-size:0.625rem]`;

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
    return (
      <div className="py-2 text-[12px] text-[var(--fg-muted)]">Loading...</div>
    );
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
                  <TD>{result.player?.name || "—"}</TD>
                  <TD>{result.policy_version.label}</TD>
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
  const [executionBackend, setExecutionBackend] = useState("mock");
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const filteredDivisions = divisions.filter(
    (division) => division.league.id === roundLeagueId,
  );

  const selectedLeague = leagues.find((league) => league.id === roundLeagueId);
  const selectedModEnvConfigs = selectedLeague
    ? modEnvConfigs.filter((entry) => entry.mod.id === selectedLeague.mod.id)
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
    setCreating(true);
    setFormError(null);
    try {
      await apiPost("/v2/rounds", {
        division_id: roundDivisionId,
        execution_backend: executionBackend,
        round_config: {
          mod_id: selectedLeague.mod.id,
        },
      });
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
            ? `${selectedLeague.mod.name} (${selectedModEnvConfigs.length} env config${selectedModEnvConfigs.length === 1 ? "" : "s"} registered)`
            : "Select a league to view its mod."}
        </div>
      </Field>
      <Field label="Execution backend">
        <select
          className={selectClassName}
          value={executionBackend}
          onChange={(event) => setExecutionBackend(event.target.value)}
        >
          <option value="mock">Mock</option>
          <option value="dispatch">Dispatch</option>
        </select>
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
