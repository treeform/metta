"use client";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import type { CoworldPublic } from "@observatory/lib/api";

import {
  COWORLD_UPLOAD_COMMAND,
  coworldManifest,
  formatBytes,
  totalRoles,
} from "../coworldView";
import { apiGet, formatDate } from "../shared";
import { useAsync } from "../hooks/useAsync";
import { useV2Explorer } from "../V2ExplorerContext";

export function MyWorldsTab() {
  const { setDetailView } = useV2Explorer();
  const coworldsState = useAsync<CoworldPublic[]>(
    () => apiGet<CoworldPublic[]>("/v2/coworlds?limit=200"),
    [],
  );

  if (coworldsState.loading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-[var(--text-muted)]">
        Loading...
      </div>
    );
  }
  if (coworldsState.error) {
    return (
      <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
        {coworldsState.error.message}
      </div>
    );
  }

  const coworlds = coworldsState.data ?? [];

  return (
    <div className="space-y-5">
      {coworlds.length === 0 ? (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="mb-3 text-[13px] text-[var(--fg-muted)] italic">
            No worlds uploaded yet.
          </div>
          <CopyCodeBlock code={COWORLD_UPLOAD_COMMAND} label="Upload command" />
        </div>
      ) : (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <Table theme="light">
            <TableHeader>
              <TH>World</TH>
              <TH>Roles</TH>
              <TH>Variants</TH>
              <TH>Size</TH>
              <TH>Uploaded</TH>
            </TableHeader>
            <TableBody>
              {coworlds.map((coworld) => {
                const manifest = coworldManifest(coworld);
                return (
                  <TR key={coworld.id}>
                    <TD>
                      <button
                        type="button"
                        onClick={() =>
                          setDetailView({ type: "coworld", id: coworld.id })
                        }
                        className="text-left font-medium text-[var(--ink)] underline decoration-[var(--border-strong)] underline-offset-3 hover:decoration-[var(--accent-strong)]"
                      >
                        {coworld.name}:{coworld.version}
                      </button>
                      <div className="mt-1 max-w-[420px] text-[12px] text-[var(--fg-muted)]">
                        {manifest.game.description}
                      </div>
                    </TD>
                    <TD>{totalRoles(manifest)}</TD>
                    <TD>{manifest.variants.length}</TD>
                    <TD>{formatBytes(coworld.size_bytes)}</TD>
                    <TD>{formatDate(coworld.created_at)}</TD>
                  </TR>
                );
              })}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
