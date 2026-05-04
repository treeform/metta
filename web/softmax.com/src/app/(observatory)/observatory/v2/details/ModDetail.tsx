"use client";

import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";

import { DetailHeader } from "../components/DetailHeader";
import {
  EmptyTableRow,
  formatDate,
  formatOptional,
  ICONS,
  IconLabel,
  SectionHeader,
} from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function ModDetail({ modId }: { modId: string }) {
  const { data, setDetailView, setActiveTab } = useV2Explorer();
  const mod = data.mods.find((m) => m.id === modId);
  if (!mod) return null;

  const modEnvConfigs = data.modEnvConfigs.filter(
    (entry) => entry.mod.id === mod.id,
  );

  return (
    <div className="space-y-6">
      <DetailHeader
        breadcrumbs={[
          {
            label: "Leagues",
            onClick: () => {
              setDetailView(null);
              setActiveTab("leagues");
            },
          },
          {
            label: mod.game.name,
            onClick: () => setDetailView({ type: "game", id: mod.game.id }),
          },
          { label: mod.name },
        ]}
        title={mod.name}
        subtitle={
          <>
            {mod.game.name} · {mod.slug}
            {mod.description && ` · ${mod.description}`}
          </>
        }
      />

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Env Configs ({modEnvConfigs.length})</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>Env Config</TH>
            <TH>Agents</TH>
            <TH>Compat</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {modEnvConfigs.length === 0 ? (
              <EmptyTableRow
                colSpan={4}
                message="No env configs linked to this mod."
              />
            ) : (
              modEnvConfigs.map((entry) => (
                <TR key={entry.id}>
                  <TD>
                    <div className="font-medium">
                      <IconLabel icon={ICONS.envConfig}>
                        {entry.env_config.name ?? entry.env_config.id}
                      </IconLabel>
                    </div>
                  </TD>
                  <TD>{formatOptional(entry.env_config.num_agents)}</TD>
                  <TD>{formatOptional(entry.env_config.compat_version)}</TD>
                  <TD>{formatDate(entry.created_at)}</TD>
                </TR>
              ))
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
