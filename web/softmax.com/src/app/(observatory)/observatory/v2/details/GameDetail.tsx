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
import { EnvConfigLink } from "../components/EnvConfigLink";
import {
  EmptyTableRow,
  formatDate,
  formatOptional,
  ICONS,
  IconLabel,
  SectionHeader,
} from "../shared";
import { useV2Explorer } from "../V2ExplorerContext";

export function GameDetail({ gameId }: { gameId: string }) {
  const { data, setDetailView } = useV2Explorer();
  const game = data.games.find((g) => g.id === gameId);
  if (!game) return null;

  const leagues = data.leagues.filter((l) => l.game.id === game.id);
  const mods = data.mods.filter((m) => m.game.id === game.id);
  const modIdsForGame = new Set(mods.map((m) => m.id));
  const modEnvConfigs = data.modEnvConfigs.filter((entry) =>
    modIdsForGame.has(entry.mod.id),
  );

  return (
    <div className="space-y-6">
      <DetailHeader
        title={game.name}
        subtitle={
          <>
            {game.slug} · owner {game.owner_user_id} · created{" "}
            {formatDate(game.created_at)}
          </>
        }
      />

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Leagues ({leagues.length})</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>League</TH>
            <TH>Mod</TH>
            <TH>Commissioner</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {leagues.length ? (
              leagues.map((league) => (
                <TR
                  key={league.id}
                  className="cursor-pointer hover:bg-[var(--surface-alt)]"
                  onClick={() =>
                    setDetailView({ type: "league", id: league.id })
                  }
                >
                  <TD>
                    <div className="font-medium text-[var(--accent-strong)]">
                      <IconLabel icon={ICONS.league}>{league.name}</IconLabel>
                    </div>
                    <div className="text-xs text-[var(--text-muted)]">
                      {league.slug}
                    </div>
                  </TD>
                  <TD>{league.mod.name}</TD>
                  <TD>{league.commissioner_key}</TD>
                  <TD>{formatDate(league.created_at)}</TD>
                </TR>
              ))
            ) : (
              <EmptyTableRow colSpan={4} message="No leagues for this game." />
            )}
          </TableBody>
        </Table>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Mods ({mods.length})</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>Mod</TH>
            <TH>Owner</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {mods.length ? (
              mods.map((mod) => (
                <TR
                  key={mod.id}
                  className="cursor-pointer hover:bg-[var(--surface-alt)]"
                  onClick={() => setDetailView({ type: "mod", id: mod.id })}
                >
                  <TD>
                    <div className="font-medium text-[var(--accent-strong)]">
                      <IconLabel icon={ICONS.mod}>{mod.name}</IconLabel>
                    </div>
                    <div className="text-xs text-[var(--text-muted)]">
                      {mod.slug}
                    </div>
                  </TD>
                  <TD>{mod.owner_user_id}</TD>
                  <TD>{formatDate(mod.created_at)}</TD>
                </TR>
              ))
            ) : (
              <EmptyTableRow colSpan={3} message="No mods for this game." />
            )}
          </TableBody>
        </Table>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <SectionHeader>Mod Env Configs ({modEnvConfigs.length})</SectionHeader>
        <Table theme="light">
          <TableHeader>
            <TH>Mod</TH>
            <TH>Env Config</TH>
            <TH>Agents</TH>
            <TH>Compat</TH>
            <TH>Created</TH>
          </TableHeader>
          <TableBody>
            {modEnvConfigs.length ? (
              modEnvConfigs.map((entry) => (
                <TR
                  key={entry.id}
                  className="cursor-pointer hover:bg-[var(--surface-alt)]"
                  onClick={() =>
                    setDetailView({ type: "mod", id: entry.mod.id })
                  }
                >
                  <TD>
                    <div className="font-medium">
                      <IconLabel icon={ICONS.mod}>{entry.mod.name}</IconLabel>
                    </div>
                  </TD>
                  <TD>
                    <EnvConfigLink
                      envConfigId={entry.env_config.id}
                      label={entry.env_config.name ?? entry.env_config.id}
                    />
                  </TD>
                  <TD>{formatOptional(entry.env_config.num_agents)}</TD>
                  <TD>{formatOptional(entry.env_config.compat_version)}</TD>
                  <TD>{formatDate(entry.created_at)}</TD>
                </TR>
              ))
            ) : (
              <EmptyTableRow
                colSpan={5}
                message="No mod env configs for this game."
              />
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
