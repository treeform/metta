"use client";

import clsx from "clsx";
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

import { SubmissionWizard } from "./components/SubmissionWizard";
import { useMyOverview } from "./hooks/useMyOverview";
import { apiPatch, apiPost, formatDate, StatusTag } from "./shared";
import { useV2Explorer } from "./V2ExplorerContext";

type YouSubTab = "overview" | "submit";

export function YouTab() {
  const { data: explorerData, refreshData } = useV2Explorer();
  const { data, loading, error, refresh } = useMyOverview();
  const [subTab, setSubTab] = useState<YouSubTab>("overview");

  return (
    <div className="space-y-6">
      <SubTabs active={subTab} onChange={setSubTab} />
      {subTab === "overview" ? (
        renderOverview()
      ) : (
        <SubmissionWizard
          leagues={explorerData.leagues}
          onSubmitted={() => {
            void refreshData();
            void refresh();
          }}
        />
      )}
    </div>
  );

  function renderOverview() {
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
        <Section title="Players" action={<AddPlayer onAdded={refresh} />}>
          <PlayersList
            players={data.players}
            memberships={data.memberships}
            onRenamed={refresh}
          />
        </Section>

        <Section title="Policies">
          <PolicyVersionsList policyVersions={data.policyVersions} />
        </Section>

        <Section title="Submissions">
          <SubmissionsList
            submissions={data.submissions}
            memberships={data.memberships}
          />
        </Section>
      </div>
    );
  }
}

function SubTabs({
  active,
  onChange,
}: {
  active: YouSubTab;
  onChange: (next: YouSubTab) => void;
}) {
  const tabs: { key: YouSubTab; label: string }[] = [
    { key: "overview", label: "Overview" },
    { key: "submit", label: "Submit policy" },
  ];
  return (
    <div className="flex gap-1 border-b border-[var(--border)]">
      {tabs.map((t) => {
        const isActive = active === t.key;
        return (
          <button
            key={t.key}
            type="button"
            onClick={() => onChange(t.key)}
            className={clsx(
              "-mb-px appearance-none border-0 border-b-2 bg-transparent px-3 py-2 text-[12px] font-semibold transition-colors duration-100 outline-none",
              isActive
                ? "border-[var(--accent-strong)] text-[var(--foreground)]"
                : "border-transparent text-[var(--text-muted)] hover:text-[var(--accent)]",
            )}
          >
            {t.label}
          </button>
        );
      })}
    </div>
  );
}

function Section({
  title,
  action,
  children,
}: {
  title: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section>
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 className="text-[11px] font-semibold tracking-[0.12em] text-[var(--fg-muted)] uppercase">
          {title}
        </h2>
        {action ?? null}
      </div>
      {children}
    </section>
  );
}

function AddPlayer({ onAdded }: { onAdded: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setOpen(false);
    setName("");
    setError(null);
  };

  const handleSave = async () => {
    const trimmed = name.trim();
    if (!trimmed) return;
    setSaving(true);
    setError(null);
    try {
      await apiPost<PlayerResponse>("/players", { name: trimmed });
      reset();
      onAdded();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  if (!open) {
    return (
      <Button theme="tertiary" size="sm" onClick={() => setOpen(true)}>
        Add player
      </Button>
    );
  }
  return (
    <div className="flex items-center gap-2">
      <input
        className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-sm focus:border-[var(--accent)] focus:outline-none"
        value={name}
        autoFocus
        disabled={saving}
        placeholder="Player name"
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") void handleSave();
          if (e.key === "Escape") reset();
        }}
      />
      {error ? (
        <span className="text-[11px] text-[#b36e4e]">{error}</span>
      ) : null}
      <Button theme="tertiary" size="sm" onClick={reset} disabled={saving}>
        Cancel
      </Button>
      <Button
        theme="primary"
        size="sm"
        onClick={() => void handleSave()}
        disabled={saving || !name.trim()}
      >
        {saving ? "Saving…" : "Add"}
      </Button>
    </div>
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
  const { setDetailView } = useV2Explorer();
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
            <button
              type="button"
              className="font-medium text-[var(--accent-strong)] hover:underline"
              onClick={() => setDetailView({ type: "player", id: player.id })}
            >
              {player.name}
            </button>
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
  const { setDetailView } = useV2Explorer();
  if (policyVersions.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No policies. Upload one via the CLI.
      </div>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TH>Policy</TH>
        <TH>Version</TH>
        <TH>Player</TH>
        <TH>Created</TH>
      </TableHeader>
      <TableBody>
        {policyVersions.slice(0, 20).map((p) => (
          <TR key={p.policy_version_id}>
            <TD>{p.policy_name}</TD>
            <TD>v{p.version}</TD>
            <TD>
              {p.player_id && p.player_name ? (
                <button
                  type="button"
                  className="font-medium text-[var(--accent-strong)] hover:underline"
                  onClick={() =>
                    setDetailView({ type: "player", id: p.player_id! })
                  }
                >
                  {p.player_name}
                </button>
              ) : (
                <span className="text-[var(--fg-muted)] italic">unbound</span>
              )}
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
  memberships,
}: {
  submissions: LeagueSubmissionPublic[];
  memberships: LeaguePolicyMembershipPublic[];
}) {
  const { setActiveTab, setDetailView } = useV2Explorer();
  if (submissions.length === 0) {
    return (
      <div className="text-sm text-[var(--fg-muted)] italic">
        No submissions yet.
      </div>
    );
  }
  const membershipsById = memberships.reduce<
    Record<string, LeaguePolicyMembershipPublic>
  >((acc, m) => {
    acc[m.id] = m;
    return acc;
  }, {});
  return (
    <Table>
      <TableHeader>
        <TH>Policy</TH>
        <TH>League</TH>
        <TH>Division</TH>
        <TH>Status</TH>
        <TH>Created</TH>
      </TableHeader>
      <TableBody>
        {submissions.map((s) => {
          const membership = s.league_policy_membership_id
            ? membershipsById[s.league_policy_membership_id]
            : undefined;
          const division = membership?.division;
          return (
            <TR key={s.id}>
              <TD>{s.policy_version.label}</TD>
              <TD>
                <NavLink
                  onClick={() => {
                    setActiveTab("leagues");
                    setDetailView({ type: "league", id: s.league.id });
                  }}
                >
                  {s.league.name}
                </NavLink>
              </TD>
              <TD>
                {division ? (
                  <NavLink
                    onClick={() => {
                      setActiveTab("divisions");
                      setDetailView({ type: "division", id: division.id });
                    }}
                  >
                    {division.name}
                  </NavLink>
                ) : (
                  <span className="text-[var(--fg-muted)] italic">—</span>
                )}
              </TD>
              <TD>
                <StatusTag status={s.status} />
              </TD>
              <TD>{formatDate(s.created_at)}</TD>
            </TR>
          );
        })}
      </TableBody>
    </Table>
  );
}

function NavLink({
  onClick,
  children,
}: {
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      className="font-medium text-[var(--accent-strong)] hover:underline"
      onClick={onClick}
    >
      {children}
    </button>
  );
}
