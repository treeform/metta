"use client";
import { use, useEffect, useMemo, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Button } from "@observatory/components/Button";
import { SoftmaxGuard } from "@observatory/components/SoftmaxGuard";
import { Spinner } from "@observatory/components/Spinner";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { getDisplayMessage } from "@observatory/lib/error-classification";
import type { BedrockUsageRow } from "@observatory/lib/repo";

const PERIODS = ["day", "week", "month", "all"] as const;

function extractEmail(arn: string): string {
  // arn:aws:sts::...:assumed-role/.../slava@softmax.com -> slava@softmax.com
  const parts = arn.split("/");
  return parts[parts.length - 1] || arn;
}

function normalizeModelId(modelId: string): string {
  const last = modelId.split("/").pop() || modelId;
  return last.replace(/^([a-z]{2}\.)?anthropic\./, "");
}

function displayModelName(normalized: string, allNormalized: string[]): string {
  // strip date-version suffix like "-20251001-v1:0" or "-v1"
  const match = normalized.match(/^(.+?)-(\d{8}.*|v\d+)$/);
  if (!match) return normalized;
  const [, base, qualifier] = match;
  const isUnique = allNormalized.every(
    (n) => n === normalized || !n.startsWith(base + "-"),
  );
  return isUnique ? base : `${base} (${qualifier})`;
}

type MergedRow = BedrockUsageRow & { displayModel: string };

function mergeRows(rows: BedrockUsageRow[]): MergedRow[] {
  const grouped = new Map<string, MergedRow>();
  for (const row of rows) {
    const norm = normalizeModelId(row.model_id);
    const k = `${row.user_arn}\0${norm}`;
    const existing = grouped.get(k);
    if (existing) {
      existing.invocations += row.invocations;
      existing.input_tokens += row.input_tokens;
      existing.cache_read_tokens += row.cache_read_tokens;
      existing.cache_write_tokens += row.cache_write_tokens;
      existing.output_tokens += row.output_tokens;
    } else {
      grouped.set(k, { ...row, displayModel: norm });
    }
  }
  const merged = Array.from(grouped.values());
  const allNormalized = [...new Set(merged.map((r) => r.displayModel))];
  for (const row of merged) {
    row.displayModel = displayModelName(row.displayModel, allNormalized);
  }
  return merged;
}

function formatNumber(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return n.toString();
}

export default function BedrockUsagePage() {
  const { repo } = use(AppContext);
  const [period, setPeriod] = useState<string>("week");
  const [rawRows, setRawRows] = useState<BedrockUsageRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const rows = useMemo(() => mergeRows(rawRows), [rawRows]);

  const refresh = async (p: string) => {
    setLoading(true);
    setError(null);
    try {
      const response = await repo.getBedrockUsage(p);
      setRawRows(response.rows);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? getDisplayMessage(err)
          : "Failed to load Bedrock usage",
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refresh(period);
  }, [period]);

  return (
    <SoftmaxGuard>
      <div className="p-6">
        <div className="mb-4">
          <h2 className="text-xl font-semibold">Bedrock Usage</h2>
          <p className="text-foreground-muted text-sm">
            Token usage by user and model from Bedrock invocation logs.
          </p>
        </div>

        <div className="mb-4 flex items-center gap-2">
          {PERIODS.map((p) => (
            <button
              key={p}
              className={`rounded px-3 py-1.5 text-sm ${
                period === p
                  ? "bg-foreground text-surface"
                  : "border-border-strong text-foreground-subtle border"
              }`}
              onClick={() => setPeriod(p)}
            >
              {p.charAt(0).toUpperCase() + p.slice(1)}
            </button>
          ))}
          {loading && <Spinner size="sm" />}
        </div>

        {error ? (
          <div>
            <div className="mb-4 text-red-600">{error}</div>
            <Button onClick={() => refresh(period)} theme="primary">
              Retry
            </Button>
          </div>
        ) : !loading && rows.length === 0 ? (
          <p className="text-foreground-muted">
            No usage data for this period.
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TH>User</TH>
              <TH>Model</TH>
              <TH className="text-right">Invocations</TH>
              <TH className="text-right">Input</TH>
              <TH className="text-right">Cache Read</TH>
              <TH className="text-right">Cache Write</TH>
              <TH className="text-right">Output</TH>
            </TableHeader>
            <TableBody>
              {rows.map((row, i) => (
                <TR key={i}>
                  <TD className="font-medium">{extractEmail(row.user_arn)}</TD>
                  <TD className="text-foreground-subtle">{row.displayModel}</TD>
                  <TD className="text-foreground-subtle text-right">
                    {formatNumber(row.invocations)}
                  </TD>
                  <TD className="text-foreground-subtle text-right">
                    {formatNumber(row.input_tokens)}
                  </TD>
                  <TD className="text-foreground-subtle text-right">
                    {formatNumber(row.cache_read_tokens)}
                  </TD>
                  <TD className="text-foreground-subtle text-right">
                    {formatNumber(row.cache_write_tokens)}
                  </TD>
                  <TD className="text-foreground-subtle text-right">
                    {formatNumber(row.output_tokens)}
                  </TD>
                </TR>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
    </SoftmaxGuard>
  );
}
