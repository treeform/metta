import { Card } from "@observatory/components/Card";
import { LinkButton } from "@observatory/components/LinkButton";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { ASSAY_STATUS_COLORS } from "@observatory/lib/assay";
import { policyVersionRoute } from "@observatory/lib/routes";

import { CancelAssayRunButton } from "./CancelAssayRunButton";

export default async function AssayRunPage(props: {
  params: Promise<{ runId: string }>;
}) {
  const { runId } = await props.params;

  const repo = await getRepo();

  const run = await repo.getAssayRun(runId);

  let isOwner = false;
  try {
    const whoami = await repo.whoami();
    isOwner = whoami.owner_user_id === run.user_id;
  } catch {
    // Ownership check failed, default to not showing cancel button
  }

  const status = run.status;
  const isPending = status === "pending";
  const isTerminal = status === "completed" || status === "failed";

  const results = isPending ? undefined : await repo.getAssayResults(runId);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <ServerDebugDrain />

      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-foreground-muted text-xs font-semibold tracking-wide uppercase">
            Assay Run
          </p>
          <p className="text-foreground-muted font-mono text-xs">{run.id}</p>
          {run.name && (
            <h1 className="text-foreground text-2xl font-semibold">
              {run.name}
            </h1>
          )}
          <div className="text-foreground-muted flex flex-wrap gap-3 text-sm">
            <span>
              Status:{" "}
              <span className={ASSAY_STATUS_COLORS[status] ?? ""}>
                {status}
              </span>
            </span>
            <span>
              Jobs: {run.completed_jobs}/{run.total_jobs}
              {run.failed_jobs > 0 && (
                <span className="ml-1 text-red-500">
                  ({run.failed_jobs} failed)
                </span>
              )}
            </span>
          </div>
        </div>
        <LinkButton
          href={policyVersionRoute(run.policy_version_id)}
          theme="tertiary"
        >
          &larr; Back to policy version
        </LinkButton>
      </div>

      {results?.axes && results.axes.length > 0 && (
        <Card title="Axis Scores">
          <Table>
            <TableHeader>
              <TH>Axis</TH>
              <TH className="text-right">Score</TH>
            </TableHeader>
            <TableBody>
              {results.axes.map((axis) => (
                <TR key={axis.axis}>
                  <TD className="capitalize">{axis.axis}</TD>
                  <TD className="text-right font-mono">
                    {axis.score.toFixed(2)}
                  </TD>
                </TR>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}

      {results?.missions && Object.keys(results.missions).length > 0 && (
        <Card title="Per-Mission Metrics">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TH>Mission</TH>
                <TH className="text-right">Reward Var</TH>
                <TH className="text-right">Non-Zero %</TH>
                <TH className="text-right">Timeout %</TH>
                <TH className="text-right">Move Success</TH>
                <TH className="text-right">Action Failed</TH>
                <TH className="text-right">Stuck Steps</TH>
              </TableHeader>
              <TableBody>
                {Object.entries(results.missions).map(([name, m]) => (
                  <TR key={name}>
                    <TD>{name}</TD>
                    <TD className="text-right font-mono">
                      {(m.reward_variance ?? 0).toFixed(3)}
                    </TD>
                    <TD className="text-right font-mono">
                      {(m.non_zero_episode_pct ?? 0).toFixed(1)}
                    </TD>
                    <TD className="text-right font-mono">
                      {(m.timeout_rate ?? 0).toFixed(1)}
                    </TD>
                    <TD className="text-right font-mono">
                      {(m.mean_move_success ?? 0).toFixed(0)}
                    </TD>
                    <TD className="text-right font-mono">
                      {(m.mean_action_failed ?? 0).toFixed(0)}
                    </TD>
                    <TD className="text-right font-mono">
                      {(m.mean_stuck_steps ?? 0).toFixed(1)}
                    </TD>
                  </TR>
                ))}
              </TableBody>
            </Table>
          </div>
        </Card>
      )}

      {isPending && (
        <Card>
          <div className="text-foreground-muted py-8 text-center text-sm">
            Assay run is still pending. Results will appear here once jobs
            complete.
          </div>
          {isOwner && (
            <div className="flex justify-center pb-4">
              <CancelAssayRunButton runId={runId} />
            </div>
          )}
        </Card>
      )}

      {isTerminal &&
        results &&
        (!results.axes || results.axes.length === 0) &&
        (!results.missions || Object.keys(results.missions).length === 0) && (
          <Card>
            <div className="text-foreground-muted py-8 text-center text-sm">
              No scoring results available for this run.
            </div>
          </Card>
        )}
    </div>
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ runId: string }>;
}) {
  const { runId } = await params;
  return {
    title: `Assay Run ${runId.slice(0, 8)} | Observatory`,
  };
}
