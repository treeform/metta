"use client";

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import clsx from "clsx";

import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type {
  ContainerImageResponse,
  CoworldPublic,
  LeaguePolicyMembershipPublic,
  LeaguePublic,
  LeagueSubmissionPublic,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import {
  COWORLD_POLICY_UPLOAD_COMMAND,
  COWORLD_UPLOAD_COMMAND,
  coworldManifest,
} from "../coworldView";
import { apiGet, EmptyTableRow, formatDate, SectionHeader } from "../shared";
import { ChampionBadge, Chip, StatusDot } from "../components/primitives";
import { useAsync } from "../hooks/useAsync";
import { useV2Explorer } from "../V2ExplorerContext";

const POLICY_PAGE_SIZE = 10;
const UPLOAD_SCOPES = [
  { key: "all", label: "All" },
  { key: "mine", label: "Yours" },
] as const;

type UploadScope = (typeof UPLOAD_SCOPES)[number]["key"];

type UploadsData = {
  images: ContainerImageResponse[];
  coworlds: CoworldPublic[];
  policies: V2PolicyVersionRow[];
  submissions: LeagueSubmissionPublic[];
  memberships: LeaguePolicyMembershipPublic[];
};

type LeagueAssociation = {
  name: string;
  champion: boolean;
};

function uploadListQuery(scope: UploadScope): string {
  const params = new URLSearchParams({ limit: "200" });
  if (scope === "mine") {
    params.set("mine", "true");
  }
  return params.toString();
}

function UploadScopeFilter({
  scope,
  onScopeChange,
}: {
  scope: UploadScope;
  onScopeChange: (scope: UploadScope) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Upload owner filter"
      className="inline-flex rounded-[3px] border border-[var(--border)] bg-[var(--surface)] p-0.5"
    >
      {UPLOAD_SCOPES.map((option) => {
        const active = scope === option.key;
        return (
          <button
            key={option.key}
            type="button"
            aria-pressed={active}
            onClick={() => onScopeChange(option.key)}
            className={clsx(
              "rounded-[2px] px-3 py-1 text-[12px] font-semibold transition-colors",
              active
                ? "bg-[var(--cta)] text-[var(--cta-foreground)]"
                : "text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--ink)]",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function UploadSection({
  title,
  command,
  children,
}: {
  title: string;
  command?: string;
  children: ReactNode;
}) {
  return (
    <section className="space-y-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <SectionHeader>{title}</SectionHeader>
        {command == null ? null : (
          <div className="w-full lg:max-w-[560px]">
            <CopyCodeBlock code={command} label="Upload command" />
          </div>
        )}
      </div>
      {children}
    </section>
  );
}

function addLeagueAssociation(
  map: Map<string, LeagueAssociation[]>,
  policyVersionId: string,
  leagueName: string,
  champion: boolean,
) {
  const associations = map.get(policyVersionId) ?? [];
  const existing = associations.find((entry) => entry.name === leagueName);
  if (existing) {
    existing.champion ||= champion;
  } else {
    associations.push({ name: leagueName, champion });
  }
  map.set(policyVersionId, associations);
}

function LeagueNames({ associations }: { associations: LeagueAssociation[] }) {
  if (associations.length === 0) {
    return <span className="text-[12px] text-[var(--fg-muted)]">—</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {associations.map((association) => (
        <span key={association.name} className="inline-flex items-center gap-1">
          <Chip tone="info">{association.name}</Chip>
          {association.champion ? <ChampionBadge /> : null}
        </span>
      ))}
    </div>
  );
}

function leaguesForCoworld(
  leaguesByCoworldName: Map<string, LeaguePublic[]>,
  coworld: CoworldPublic,
) {
  return (leaguesByCoworldName.get(coworld.name) ?? []).map(
    (league) => league.name,
  );
}

function imageUploadStatus(image: ContainerImageResponse) {
  if (image.public_image_uri != null) return "published";
  if (image.status === "ready") return "uploaded";
  return image.status;
}

export function UploadsTab() {
  const { data: explorerData, setDetailView } = useV2Explorer();
  const [uploadScope, setUploadScope] = useState<UploadScope>("all");
  const [policyPage, setPolicyPage] = useState(0);
  const uploadsQuery = useMemo(
    () => uploadListQuery(uploadScope),
    [uploadScope],
  );
  const uploadsState = useAsync<UploadsData>(async () => {
    const [images, coworlds, policies, submissions, memberships] =
      await Promise.all([
        apiGet<ContainerImageResponse[]>(
          `/v2/container_images?${uploadsQuery}`,
        ),
        apiGet<CoworldPublic[]>(`/v2/coworlds?${uploadsQuery}`),
        apiGet<V2PolicyVersionRow[]>(`/v2/policy-versions?${uploadsQuery}`),
        apiGet<LeagueSubmissionPublic[]>(
          `/v2/league-submissions?${uploadsQuery}`,
        ),
        apiGet<LeaguePolicyMembershipPublic[]>(
          `/v2/league-policy-memberships?${uploadsQuery}`,
        ),
      ]);
    return { images, coworlds, policies, submissions, memberships };
  }, [uploadsQuery]);

  const leaguesByCoworldName = useMemo(() => {
    const result = new Map<string, LeaguePublic[]>();
    for (const league of explorerData.leagues) {
      const coworldName = league.game.coworld_name;
      if (coworldName == null) continue;
      const leagues = result.get(coworldName) ?? [];
      leagues.push(league);
      result.set(coworldName, leagues);
    }
    return result;
  }, [explorerData.leagues]);

  const policyLeagueNames = useMemo(() => {
    const result = new Map<string, LeagueAssociation[]>();
    for (const membership of uploadsState.data?.memberships ?? []) {
      addLeagueAssociation(
        result,
        membership.policy_version.id,
        membership.league.name,
        membership.is_active && membership.is_champion,
      );
    }
    for (const submission of uploadsState.data?.submissions ?? []) {
      addLeagueAssociation(
        result,
        submission.policy_version.id,
        submission.league.name,
        false,
      );
    }
    return result;
  }, [uploadsState.data?.memberships, uploadsState.data?.submissions]);

  if (uploadsState.loading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-[var(--text-muted)]">
        Loading...
      </div>
    );
  }
  if (uploadsState.error) {
    return (
      <div className="rounded border border-[rgba(138,42,42,0.35)] bg-[rgba(138,42,42,0.08)] px-3 py-2 text-sm text-[var(--err)]">
        {uploadsState.error.message}
      </div>
    );
  }

  const uploads = uploadsState.data ?? {
    images: [],
    coworlds: [],
    policies: [],
    submissions: [],
    memberships: [],
  };
  const policyPageCount = Math.max(
    1,
    Math.ceil(uploads.policies.length / POLICY_PAGE_SIZE),
  );
  const currentPolicyPage = Math.min(policyPage, policyPageCount - 1);
  const visiblePolicies = uploads.policies.slice(
    currentPolicyPage * POLICY_PAGE_SIZE,
    (currentPolicyPage + 1) * POLICY_PAGE_SIZE,
  );

  return (
    <div className="space-y-5">
      <div className="flex justify-end">
        <UploadScopeFilter
          scope={uploadScope}
          onScopeChange={(nextScope) => {
            setUploadScope(nextScope);
            setPolicyPage(0);
          }}
        />
      </div>

      <UploadSection title="Coworlds" command={COWORLD_UPLOAD_COMMAND}>
        <Table theme="light">
          <TableHeader>
            <TH>Coworld</TH>
            <TH>Leagues</TH>
            <TH>Uploaded</TH>
          </TableHeader>
          <TableBody>
            {uploads.coworlds.length === 0 ? (
              <EmptyTableRow colSpan={3} message="No coworlds uploaded yet." />
            ) : (
              uploads.coworlds.map((coworld) => {
                const manifest = coworldManifest(coworld);
                return (
                  <TR key={coworld.id}>
                    <TD>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            setDetailView({ type: "coworld", id: coworld.id })
                          }
                          className="text-left font-medium text-[var(--ink)] underline decoration-[var(--border-strong)] underline-offset-3 hover:decoration-[var(--accent-strong)]"
                        >
                          {coworld.name}:{coworld.version}
                        </button>
                        {coworld.canonical ? (
                          <Chip tone="ok">Canonical</Chip>
                        ) : null}
                      </div>
                      <div className="mt-1 max-w-[420px] text-[12px] text-[var(--fg-muted)]">
                        {manifest.game.description}
                      </div>
                    </TD>
                    <TD>
                      <LeagueNames
                        associations={leaguesForCoworld(
                          leaguesByCoworldName,
                          coworld,
                        ).map((name) => ({ name, champion: false }))}
                      />
                    </TD>
                    <TD>{formatDate(coworld.created_at)}</TD>
                  </TR>
                );
              })
            )}
          </TableBody>
        </Table>
      </UploadSection>

      <UploadSection title="Policies" command={COWORLD_POLICY_UPLOAD_COMMAND}>
        <Table theme="light">
          <TableHeader>
            <TH>Policy</TH>
            <TH>Leagues</TH>
            <TH>Player</TH>
            <TH>Uploaded</TH>
          </TableHeader>
          <TableBody>
            {uploads.policies.length === 0 ? (
              <EmptyTableRow colSpan={4} message="No policies uploaded yet." />
            ) : (
              visiblePolicies.map((policy) => (
                <TR key={policy.policy_version_id}>
                  <TD>
                    <a
                      href={`/observatory/policies/versions/${policy.policy_version_id}`}
                      className="font-medium text-[var(--ink)] underline decoration-[var(--border-strong)] underline-offset-3 hover:decoration-[var(--accent-strong)]"
                    >
                      {policy.policy_name}:v{policy.version}
                    </a>
                  </TD>
                  <TD>
                    <LeagueNames
                      associations={
                        policyLeagueNames.get(policy.policy_version_id) ?? []
                      }
                    />
                  </TD>
                  <TD>{policy.player_name ?? "—"}</TD>
                  <TD>{formatDate(policy.created_at)}</TD>
                </TR>
              ))
            )}
          </TableBody>
        </Table>
        {uploads.policies.length > POLICY_PAGE_SIZE ? (
          <div className="flex items-center justify-center gap-3 pt-2 text-[12px] text-[var(--fg-muted)]">
            <button
              type="button"
              onClick={() => setPolicyPage((page) => Math.max(0, page - 1))}
              disabled={currentPolicyPage === 0}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1 font-semibold text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--ink)] disabled:cursor-not-allowed disabled:opacity-40"
            >
              Previous
            </button>
            <span>
              Page {currentPolicyPage + 1} of {policyPageCount}
            </span>
            <button
              type="button"
              onClick={() =>
                setPolicyPage((page) => Math.min(policyPageCount - 1, page + 1))
              }
              disabled={currentPolicyPage >= policyPageCount - 1}
              className="rounded-[3px] border border-[var(--border)] px-3 py-1 font-semibold text-[var(--fg-muted)] hover:bg-[var(--surface-alt)] hover:text-[var(--ink)] disabled:cursor-not-allowed disabled:opacity-40"
            >
              Next
            </button>
          </div>
        ) : null}
      </UploadSection>

      <UploadSection title="Images">
        <Table theme="light">
          <TableHeader>
            <TH>Image</TH>
            <TH>Status</TH>
            <TH>Digest</TH>
            <TH>Public URI</TH>
          </TableHeader>
          <TableBody>
            {uploads.images.length === 0 ? (
              <EmptyTableRow colSpan={4} message="No images uploaded yet." />
            ) : (
              uploads.images.map((image) => {
                const status = imageUploadStatus(image);
                return (
                  <TR key={image.id}>
                    <TD>
                      <div className="font-medium text-[var(--ink)]">
                        {image.name}:v{image.version}
                      </div>
                      <code className="text-[11px] text-[var(--fg-muted)]">
                        {image.id}
                      </code>
                    </TD>
                    <TD>
                      <span className="inline-flex items-center gap-1.5">
                        <StatusDot status={status} />
                        {status}
                      </span>
                    </TD>
                    <TD>
                      <code className="text-[12px] break-all">
                        {image.image_digest ?? "—"}
                      </code>
                    </TD>
                    <TD>
                      <code className="text-[12px] break-all">
                        {image.public_image_uri ?? "—"}
                      </code>
                    </TD>
                  </TR>
                );
              })
            )}
          </TableBody>
        </Table>
      </UploadSection>
    </div>
  );
}
