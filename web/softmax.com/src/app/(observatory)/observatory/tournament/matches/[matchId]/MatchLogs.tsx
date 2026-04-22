"use client";

import { FC, use, useCallback, useState } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { ApiError } from "@observatory/lib/repo";
import { Card } from "@observatory/components/Card";

export const MatchLogs: FC<{
  matchId: string;
  policyVersionId: string;
}> = ({ matchId, policyVersionId }) => {
  const { repo } = use(AppContext);
  const [logs, setLogs] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);

  const fetchLogs = useCallback(async () => {
    if (expanded) {
      setExpanded(false);
      setLogs(null);
      return;
    }
    setLoading(true);
    setError(null);
    setExpanded(true);
    try {
      const content = await repo.getMatchArtifact(
        matchId,
        policyVersionId,
        "logs",
      );
      setLogs(content);
    } catch (e) {
      setLogs(null);
      const msg =
        e instanceof ApiError && e.message.includes("__permanent__")
          ? "You don't have permission to view logs for this match."
          : "Logs not available for this match.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [repo, matchId, policyVersionId, expanded]);

  return (
    <Card title="Logs">
      <div className="space-y-3">
        <button
          type="button"
          onClick={fetchLogs}
          disabled={loading}
          className={`cursor-pointer rounded border px-3 py-1.5 text-xs font-medium transition-colors ${
            expanded
              ? "border-ink-navy bg-ink-navy/10 text-ink-navy"
              : "border-border text-foreground-muted hover:border-foreground-muted"
          } disabled:opacity-50`}
        >
          {expanded ? "Hide Pod Logs" : "View Pod Logs"}
        </button>
        {loading && (
          <p className="text-foreground-muted text-xs">Loading logs...</p>
        )}
        {error && <p className="text-xs text-red-600">{error}</p>}
        {logs !== null && (
          <div>
            <div className="bg-surface-alt border-border flex items-center justify-between rounded-t border border-b-0 px-3 py-1.5">
              <span className="text-foreground-muted text-xs font-semibold">
                Pod Logs
              </span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(logs);
                }}
                className="text-ink-navy cursor-pointer border-none bg-transparent p-0 text-xs hover:underline"
              >
                Copy
              </button>
            </div>
            <pre className="bg-surface-alt border-border text-foreground m-0 max-h-[500px] overflow-auto rounded-b border p-3 text-[11px] break-all whitespace-pre-wrap">
              {logs}
            </pre>
          </div>
        )}
      </div>
    </Card>
  );
};
