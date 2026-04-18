"use client";

import { useState } from "react";

import { Button } from "@observatory/components/Button";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type {
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  PlayerResponse,
  V2PolicyVersionRow,
} from "@observatory/lib/api";

import { useMyOverview } from "./hooks/useMyOverview";
import { apiPatch, formatDate, StatusTag } from "./shared";

export function YouTab() {
  const { data, loading, error, refresh } = useMyOverview();

  if (loading) {
    return <div className="text-sm text-[var(--text-muted)]">Loading…</div>;
  }
  if (error) {
    return (
      <div className="rounded border border-[rgba(179,110,78,0.3)] bg-[rgba(179,110,78,0.1)] px-3 py-2 text-sm text-[var(--breaking)]">
        {error.message}
      </div>
    );
  }
  if (!data) {
    return <div className="text-sm text-[var(--text-muted)]">No data.</div>;
  }

  return (
    <div className="space-y-8">
      <Section title="Players">
        <PlayersList
          players={data.players}
          memberships={data.memberships}
          onRenamed={refresh}
        />
      </Section>

      <Section title="Policy versions">
        <PolicyVersionsList policyVersions={data.policyVersions} />
      </Section>

      <Section title="Submissions">
        <SubmissionsList submissions={data.submissions} />
      </Section>

      <Section title="Activity">
        <Activity memberships={data.memberships} />
      </Section>
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <div className="mb-2">
        <h2 className="text-[11px] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
          {title}
        </h2>
      </div>
      {children}
    </section>
  );
}

function PlayersList({
  players,
  memberships,
  onRenamed,
}: {
  players: PlayerResponse[];
  memberships: LeaguePolicyMembershipPublic[];
  onRenamed: () => void;
}) {
  if (players.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No player identities yet.
      </div>
    );
  }
  const countsByPlayer = memberships.reduce<Record<string, number>>(
    (acc, m) => {
      if (m.is_active && m.player)
        acc[m.player.id] = (acc[m.player.id] ?? 0) + 1;
      return acc;
    },
    {},
  );
  return (
    <Table>
      <TableHeader>
        <TH>Name</TH>
        <TH>Active placements</TH>
        <TH>Status</TH>
        <TH></TH>
      </TableHeader>
      <TableBody>
        {players.map((p) => (
          <PlayerRow
            key={p.id}
            player={p}
            placementCount={countsByPlayer[p.id] ?? 0}
            onRenamed={onRenamed}
          />
        ))}
      </TableBody>
    </Table>
  );
}

function PlayerRow({
  player,
  placementCount,
  onRenamed,
}: {
  player: PlayerResponse;
  placementCount: number;
  onRenamed: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(player.name);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async () => {
    const trimmed = draft.trim();
    if (!trimmed || trimmed === player.name) {
      setEditing(false);
      setDraft(player.name);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await apiPatch<PlayerResponse>(`/players/${player.id}`, {
        name: trimmed,
      });
      setEditing(false);
      onRenamed();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <TR>
      <TD>
        {editing ? (
          <div className="flex items-center gap-2">
            <input
              className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-sm focus:border-[var(--accent)] focus:outline-none"
              value={draft}
              autoFocus
              disabled={saving}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleSave();
                if (e.key === "Escape") {
                  setEditing(false);
                  setDraft(player.name);
                }
              }}
            />
            {error ? (
              <span className="text-[11px] text-[#b36e4e]">{error}</span>
            ) : null}
          </div>
        ) : (
          <span className="flex items-center gap-2">
            {player.name}
            {player.is_default ? (
              <span className="rounded-full bg-[var(--accent-soft)] px-2 py-0.5 text-[10px] font-semibold tracking-[0.08em] text-[var(--accent-strong)] uppercase">
                Default
              </span>
            ) : null}
          </span>
        )}
      </TD>
      <TD>{placementCount}</TD>
      <TD>
        <StatusTag status={player.disabled_at ? "disabled" : "active"} />
      </TD>
      <TD className="text-right">
        {editing ? (
          <div className="flex justify-end gap-2">
            <Button
              theme="tertiary"
              size="sm"
              onClick={() => {
                setEditing(false);
                setDraft(player.name);
              }}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button
              theme="primary"
              size="sm"
              onClick={() => void handleSave()}
              disabled={saving}
            >
              {saving ? "Saving…" : "Save"}
            </Button>
          </div>
        ) : (
          <Button theme="tertiary" size="sm" onClick={() => setEditing(true)}>
            Rename
          </Button>
        )}
      </TD>
    </TR>
  );
}

function PolicyVersionsList({
  policyVersions,
}: {
  policyVersions: V2PolicyVersionRow[];
}) {
  if (policyVersions.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No policy versions. Upload one via the CLI.
      </div>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TH>Policy</TH>
        <TH>Version</TH>
        <TH>Bound to</TH>
        <TH>Created</TH>
      </TableHeader>
      <TableBody>
        {policyVersions.slice(0, 20).map((p) => (
          <TR key={p.policy_version_id}>
            <TD>{p.policy_name}</TD>
            <TD>v{p.version}</TD>
            <TD
              className={
                p.player_name ? undefined : "text-[var(--fg-muted)] italic"
              }
            >
              {p.player_name ?? "unbound"}
            </TD>
            <TD>{formatDate(p.created_at)}</TD>
          </TR>
        ))}
      </TableBody>
    </Table>
  );
}

function SubmissionsList({
  submissions,
}: {
  submissions: LeagueSubmissionPublic[];
}) {
  if (submissions.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No submissions yet.
      </div>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TH>Policy</TH>
        <TH>League</TH>
        <TH>Status</TH>
        <TH>Created</TH>
      </TableHeader>
      <TableBody>
        {submissions.map((s) => (
          <TR key={s.id}>
            <TD>{s.policy_version.label}</TD>
            <TD>{s.league.name}</TD>
            <TD>
              <StatusTag status={s.status} />
            </TD>
            <TD>{formatDate(s.created_at)}</TD>
          </TR>
        ))}
      </TableBody>
    </Table>
  );
}

function Activity({
  memberships,
}: {
  memberships: LeaguePolicyMembershipPublic[];
}) {
  if (memberships.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No placements yet.
      </div>
    );
  }
  return (
    <ul className="space-y-1 text-sm">
      {memberships.slice(0, 20).map((m) => (
        <li key={m.id} className="flex items-baseline gap-3">
          <span className="w-40 text-[11px] tracking-[0.06em] text-[var(--fg-muted)] uppercase">
            {formatDate(m.start_time)}
          </span>
          <span>
            <span className="font-semibold">{m.policy_version.label}</span>{" "}
            {m.is_champion ? "champions" : "placed in"} {m.division.name}{" "}
            <span className="text-[var(--fg-muted)]">({m.league.name})</span>
            {!m.is_active ? (
              <span className="ml-2 text-[10px] tracking-[0.1em] text-[var(--fg-muted)] uppercase">
                retired
              </span>
            ) : null}
          </span>
        </li>
      ))}
    </ul>
  );
}
