"use client";

import { useMemo, useState } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import { CopyableUri } from "@observatory/components/CopyableUri";
import type { CoworldPublic } from "@observatory/lib/api";

import { DetailHeader } from "../components/DetailHeader";
import {
  COWORLD_ROLE_KEYS,
  coworldManifest,
  formatBytes,
  roleEntries,
  totalRoles,
} from "../coworldView";
import {
  apiGet,
  EmptyTableRow,
  formatDate,
  formatOptional,
  SectionHeader,
} from "../shared";
import { useAsync } from "../hooks/useAsync";
import { useV2Explorer } from "../V2ExplorerContext";

type ImageRow = {
  key: string;
  label: string;
  image: string;
  run: string;
};

function imageRows(coworld: CoworldPublic): ImageRow[] {
  const manifest = coworldManifest(coworld);
  return [
    {
      key: "game",
      label: "Game",
      image: manifest.game.runnable.image,
      run: manifest.game.runnable.run?.join(" ") ?? "",
    },
    ...COWORLD_ROLE_KEYS.flatMap((role) =>
      roleEntries(manifest, role).map((entry) => ({
        key: `${role}:${entry.id}`,
        label: `${role}: ${entry.name}`,
        image: entry.image,
        run: entry.run?.join(" ") ?? "",
      })),
    ),
  ];
}

function ManifestBlock({ manifest }: { manifest: Record<string, unknown> }) {
  const [copied, setCopied] = useState(false);
  const manifestJson = useMemo(
    () => JSON.stringify(manifest, null, 2),
    [manifest],
  );

  const handleCopy = async () => {
    await navigator.clipboard.writeText(manifestJson);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <SectionHeader>Manifest</SectionHeader>
        <button
          type="button"
          onClick={handleCopy}
          className="rounded-[3px] border border-[var(--border)] px-2 py-1 text-[11px] font-semibold text-[var(--fg-muted)] hover:text-[var(--ink)]"
          title="Copy manifest JSON"
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="max-h-[520px] overflow-auto rounded border border-[var(--border)] bg-[var(--surface-alt)] p-3 text-[11px] leading-relaxed text-[var(--fg)]">
        {manifestJson}
      </pre>
    </div>
  );
}

export function CoworldDetail({ coworldId }: { coworldId: string }) {
  const { setActiveTab, setDetailView } = useV2Explorer();
  const coworldState = useAsync<CoworldPublic>(
    () =>
      apiGet<CoworldPublic>(`/v2/coworlds/${encodeURIComponent(coworldId)}`),
    [coworldId],
  );

  if (coworldState.loading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-[var(--text-muted)]">
        Loading...
      </div>
    );
  }
  if (coworldState.error || !coworldState.data) {
    return (
      <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
        {coworldState.error?.message ?? `Coworld ${coworldId} not found`}
      </div>
    );
  }

  const coworld = coworldState.data;
  const manifest = coworldManifest(coworld);
  const images = imageRows(coworld);

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: "My worlds",
            onClick: () => {
              setDetailView(null);
              setActiveTab("my-worlds");
            },
          },
          { label: `${coworld.name}:${coworld.version}` },
        ]}
        title={coworld.name}
        subtitle={
          <>
            v{coworld.version} · {manifest.game.owner} ·{" "}
            {formatDate(coworld.created_at)}
          </>
        }
        right={<CopyableUri uri={coworld.id} label="Copy ID" />}
      />

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <SectionHeader>World</SectionHeader>
          <dl className="grid grid-cols-[120px_minmax(0,1fr)] gap-x-3 gap-y-2 text-[13px]">
            <dt className="text-[var(--fg-muted)]">Description</dt>
            <dd>{manifest.game.description}</dd>
            <dt className="text-[var(--fg-muted)]">Manifest hash</dt>
            <dd className="font-mono text-[12px] break-all">
              {coworld.manifest_hash}
            </dd>
            <dt className="text-[var(--fg-muted)]">Size</dt>
            <dd>{formatBytes(coworld.size_bytes)}</dd>
            <dt className="text-[var(--fg-muted)]">Player protocol</dt>
            <dd className="break-all">{manifest.game.protocols.player}</dd>
            <dt className="text-[var(--fg-muted)]">Global protocol</dt>
            <dd className="break-all">{manifest.game.protocols.global}</dd>
          </dl>
        </div>

        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <SectionHeader>Shape</SectionHeader>
          <dl className="grid grid-cols-[120px_minmax(0,1fr)] gap-x-3 gap-y-2 text-[13px]">
            <dt className="text-[var(--fg-muted)]">Roles</dt>
            <dd>{totalRoles(manifest)}</dd>
            <dt className="text-[var(--fg-muted)]">Players</dt>
            <dd>{manifest.player.length}</dd>
            <dt className="text-[var(--fg-muted)]">Variants</dt>
            <dd>{manifest.variants.length}</dd>
            <dt className="text-[var(--fg-muted)]">Game image</dt>
            <dd className="font-mono text-[12px] break-all">
              {manifest.game.runnable.image}
            </dd>
          </dl>
        </div>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Runnable Images ({images.length})</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>Role</TH>
            <TH>Image</TH>
            <TH>Run</TH>
          </TableHeader>
          <TableBody>
            {images.map((row) => (
              <TR key={row.key}>
                <TD>{row.label}</TD>
                <TD>
                  <code className="text-[12px] break-all">{row.image}</code>
                </TD>
                <TD>{formatOptional(row.run)}</TD>
              </TR>
            ))}
          </TableBody>
        </Table>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Variants ({manifest.variants.length})</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>ID</TH>
            <TH>Name</TH>
            <TH>Description</TH>
          </TableHeader>
          <TableBody>
            {manifest.variants.length === 0 ? (
              <EmptyTableRow colSpan={3} message="No variants." />
            ) : (
              manifest.variants.map((variant) => (
                <TR key={variant.id}>
                  <TD>
                    <code className="text-[12px]">{variant.id}</code>
                  </TD>
                  <TD>{variant.name}</TD>
                  <TD>{variant.description}</TD>
                </TR>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      <ManifestBlock manifest={coworld.manifest} />
    </div>
  );
}
