"use client";
import { Fragment, use, useEffect, useMemo, useState } from "react";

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
  const parts = arn.split("/");
  return parts[parts.length - 1] || arn;
}

function normalizeModelId(modelId: string): string {
  const last = modelId.split("/").pop() || modelId;
  return last.replace(/^([a-z]{2}\.)?anthropic\./, "");
}

function displayModelName(normalized: string, allNormalized: string[]): string {
  const match = normalized.match(/^(.+?)-(\d{8}.*|v\d+)$/);
  if (!match) return normalized;
  const [, base, qualifier] = match;
  const isUnique = allNormalized.every(
    (n) => n === normalized || !n.startsWith(base + "-"),
  );
  return isUnique ? base : `${base} (${qualifier})`;
}

type MergedRow = BedrockUsageRow & { displayModel: string };

type UserGroup = {
  email: string;
  invocations: number;
  input_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  output_tokens: number;
  models: MergedRow[];
};

function groupByUser(rows: BedrockUsageRow[]): UserGroup[] {
  const merged = new Map<string, MergedRow>();
  for (const row of rows) {
    const norm = normalizeModelId(row.model_id);
    const k = `${row.user_arn}\0${norm}`;
    const existing = merged.get(k);
    if (existing) {
      existing.invocations += row.invocations;
      existing.input_tokens += row.input_tokens;
      existing.cache_read_tokens += row.cache_read_tokens;
      existing.cache_write_tokens += row.cache_write_tokens;
      existing.output_tokens += row.output_tokens;
    } else {
      merged.set(k, { ...row, displayModel: norm });
    }
  }
  const allRows = Array.from(merged.values());
  const allNormalized = [...new Set(allRows.map((r) => r.displayModel))];
  for (const row of allRows) {
    row.displayModel = displayModelName(row.displayModel, allNormalized);
  }

  const groups = new Map<string, UserGroup>();
  for (const row of allRows) {
    const email = extractEmail(row.user_arn);
    const group = groups.get(email);
    if (group) {
      group.invocations += row.invocations;
      group.input_tokens += row.input_tokens;
      group.cache_read_tokens += row.cache_read_tokens;
      group.cache_write_tokens += row.cache_write_tokens;
      group.output_tokens += row.output_tokens;
      group.models.push(row);
    } else {
      groups.set(email, {
        email,
        invocations: row.invocations,
        input_tokens: row.input_tokens,
        cache_read_tokens: row.cache_read_tokens,
        cache_write_tokens: row.cache_write_tokens,
        output_tokens: row.output_tokens,
        models: [row],
      });
    }
  }

  return Array.from(groups.values()).sort(
    (a, b) =>
      b.input_tokens +
      5 * b.output_tokens -
      (a.input_tokens + 5 * a.output_tokens),
  );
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
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const groups = useMemo(() => groupByUser(rawRows), [rawRows]);

  const toggleExpanded = (email: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(email)) next.delete(email);
      else next.add(email);
      return next;
    });
  };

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
        ) : !loading && groups.length === 0 ? (
          <p className="text-foreground-muted">
            No usage data for this period.
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TH>User</TH>
              <TH className="text-right">Invocations</TH>
              <TH className="text-right">Input</TH>
              <TH className="text-right">Cache Read</TH>
              <TH className="text-right">Cache Write</TH>
              <TH className="text-right">Output</TH>
            </TableHeader>
            <TableBody>
              {groups.map((group) => (
                <Fragment key={group.email}>
                  <TR
                    key={group.email}
                    className="cursor-pointer"
                    onClick={() => toggleExpanded(group.email)}
                  >
                    <TD className="font-medium">
                      <span className="text-foreground-subtle mr-1.5 inline-block w-3 text-xs">
                        {expanded.has(group.email) ? "▼" : "▶"}
                      </span>
                      {group.email}
                    </TD>
                    <TD className="text-right font-medium">
                      {formatNumber(group.invocations)}
                    </TD>
                    <TD className="text-right font-medium">
                      {formatNumber(group.input_tokens)}
                    </TD>
                    <TD className="text-right font-medium">
                      {formatNumber(group.cache_read_tokens)}
                    </TD>
                    <TD className="text-right font-medium">
                      {formatNumber(group.cache_write_tokens)}
                    </TD>
                    <TD className="text-right font-medium">
                      {formatNumber(group.output_tokens)}
                    </TD>
                  </TR>
                  {expanded.has(group.email) &&
                    [...group.models]
                      .sort(
                        (a, b) =>
                          b.input_tokens +
                          5 * b.output_tokens -
                          (a.input_tokens + 5 * a.output_tokens),
                      )
                      .map((row, i) => (
                        <TR key={`${group.email}-${i}`}>
                          <TD className="text-foreground-subtle pl-8">
                            {row.displayModel}
                          </TD>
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
                </Fragment>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
    </SoftmaxGuard>
  );
}
