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
import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import { CopyableUri } from "@observatory/components/CopyableUri";
import type { CoworldUploadResponse } from "@observatory/lib/api";

import { DetailHeader } from "../components/DetailHeader";
import type { BreadcrumbItem } from "../components/Breadcrumbs";
import {
  COWORLD_ROLE_KEYS,
  type CoworldDoc,
  type CoworldDocPage,
  coworldPlayCommand,
  coworldManifest,
  roleEntries,
} from "../coworldView";
import {
  apiGet,
  EmptyTableRow,
  formatDate,
  formatOptional,
  SectionHeader,
} from "../shared";
import { useAsync } from "../hooks/useAsync";

type ImageRow = {
  key: string;
  label: string;
  image: string;
  run: string;
};

function imageRows(coworld: CoworldUploadResponse): ImageRow[] {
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

function ProtocolDocValue({ doc }: { doc: CoworldDoc }) {
  if (doc.type === "text") {
    return <span className="whitespace-pre-wrap">{doc.value}</span>;
  }

  return (
    <a
      className="text-[var(--accent-strong)] underline underline-offset-2"
      href={doc.value}
      rel="noopener noreferrer"
      target="_blank"
    >
      {doc.value}
    </a>
  );
}

function DocPageRow({ page }: { page: CoworldDocPage }) {
  return (
    <>
      <dt className="text-[var(--fg-muted)]">{page.title}</dt>
      <dd className="break-all">
        <ProtocolDocValue doc={page.content} />
      </dd>
    </>
  );
}

function DocBody({ doc }: { doc: CoworldDoc }) {
  if (doc.type === "text") {
    return (
      <div className="text-[13px] whitespace-pre-wrap text-[var(--fg)]">
        {doc.value}
      </div>
    );
  }
  return (
    <a
      className="text-[13px] break-all text-[var(--accent-strong)] underline underline-offset-2"
      href={doc.value}
      rel="noopener noreferrer"
      target="_blank"
    >
      {doc.value}
    </a>
  );
}

export function CoworldDetail({
  coworldId,
  breadcrumbPrefix,
  onBackToUploads,
}: {
  coworldId: string;
  breadcrumbPrefix?: BreadcrumbItem[];
  onBackToUploads?: () => void;
}) {
  const coworldState = useAsync<CoworldUploadResponse>(
    () =>
      apiGet<CoworldUploadResponse>(
        `/v2/coworlds/${encodeURIComponent(coworldId)}`,
      ),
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
  const createdAt =
    (coworld as CoworldUploadResponse & { created_at?: string }).created_at ??
    null;
  const docs = manifest.game.docs ?? null;
  const docPages = docs?.pages ?? [];
  const prefix: BreadcrumbItem[] = breadcrumbPrefix ?? [
    { label: "Uploads", onClick: onBackToUploads },
  ];
  const resolvedBreadcrumbs: BreadcrumbItem[] = [
    ...prefix,
    { label: `${coworld.name}:${coworld.version}` },
  ];

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={resolvedBreadcrumbs}
        title={coworld.name}
        subtitle={
          <>
            v{coworld.version} · {manifest.game.owner}
            {createdAt ? <> · {formatDate(createdAt)}</> : null}
          </>
        }
        right={<CopyableUri uri={coworld.id} label="Copy ID" />}
      />

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>World</SectionHeader>
        <dl className="mb-4 grid grid-cols-[140px_minmax(0,1fr)] gap-x-3 gap-y-2 text-[13px]">
          <dt className="text-[var(--fg-muted)]">Description</dt>
          <dd>{manifest.game.description}</dd>
          <dt className="text-[var(--fg-muted)]">Player protocol</dt>
          <dd className="break-all">
            <ProtocolDocValue doc={manifest.game.protocols.player} />
          </dd>
          <dt className="text-[var(--fg-muted)]">Global protocol</dt>
          <dd className="break-all">
            <ProtocolDocValue doc={manifest.game.protocols.global} />
          </dd>
          {docPages.map((page) => (
            <DocPageRow key={page.id} page={page} />
          ))}
        </dl>
        <CopyCodeBlock
          code={coworldPlayCommand(coworld.id)}
          label="Play command"
        />
      </div>

      {docs?.readme ? (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <SectionHeader>Readme</SectionHeader>
          <DocBody doc={docs.readme} />
        </div>
      ) : null}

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
