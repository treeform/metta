import { Card } from "@observatory/components/Card";
import {
  Table,
  TableBody,
  TableHeader,
  TD,
  TH,
  TR,
} from "@observatory/components/Table";
import type { PlayerCredentialResponseBase } from "@observatory/lib/api";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";
import { getRepo } from "@observatory/lib/repo/server";
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";

import { CreatePlayerCredentialModal } from "./CreatePlayerCredentialModal";
import { DeleteCredentialButton } from "./DeleteCredentialButton";
import { PlayerAvatarUpload } from "./PlayerAvatarUpload";

export const PlayersList = async () => {
  const repo = await getRepo();
  const players = await repo.listPlayers();
  const credentialsByPlayer = new Map<string, PlayerCredentialResponseBase[]>(
    await Promise.all(
      players.map(
        async (player) =>
          [player.id, await repo.listPlayerCredentials(player.id)] as const,
      ),
    ),
  );

  return (
    <div className="space-y-4">
      <ServerDebugDrain />
      {players.length === 0 && (
        <Card padding="md">
          <div className="text-foreground-muted text-center">
            No players found
          </div>
        </Card>
      )}
      {players.map((player) => {
        const credentials = credentialsByPlayer.get(player.id) ?? [];
        return (
          <Card key={player.id} padding="md">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-4">
                <PlayerAvatarUpload
                  playerId={player.id}
                  playerName={player.name}
                  currentAvatarUrl={player.avatar_url ?? null}
                />
                <div className="space-y-1">
                  <h2 className="text-lg font-semibold">{player.name}</h2>
                  <p className="text-foreground-muted text-sm">
                    Created{" "}
                    <span title={formatDate(player.created_at)}>
                      {formatRelativeTime(player.created_at)}
                    </span>
                  </p>
                </div>
              </div>
              <CreatePlayerCredentialModal
                playerId={player.id}
                playerName={player.name}
              />
            </div>

            <div className="mt-4 overflow-x-auto">
              <Table>
                <TableHeader>
                  <TH className="w-3/12">Credential</TH>
                  <TH className="w-3/12">Scopes</TH>
                  <TH className="w-3/12">Token Preview</TH>
                  <TH className="w-2/12">Created</TH>
                  <TH className="w-1/12">Actions</TH>
                </TableHeader>
                <TableBody>
                  {credentials.map((credential) => (
                    <TR key={credential.id}>
                      <TD className="align-middle font-medium">
                        {credential.name}
                      </TD>
                      <TD className="align-middle">
                        <span className="text-foreground-muted text-sm">
                          {credential.scopes.join(", ")}
                        </span>
                      </TD>
                      <TD className="align-middle">
                        <code className="text-foreground-muted bg-surface-alt rounded px-1 py-0.5 font-mono text-xs">
                          {credential.token_preview}
                        </code>
                      </TD>
                      <TD className="align-middle">
                        <span title={formatDate(credential.created_at)}>
                          {formatRelativeTime(credential.created_at)}
                        </span>
                      </TD>
                      <TD className="align-middle">
                        <DeleteCredentialButton
                          playerId={player.id}
                          id={credential.id}
                          name={credential.name}
                        />
                      </TD>
                    </TR>
                  ))}
                </TableBody>
              </Table>
              {credentials.length === 0 && (
                <div className="text-foreground-muted p-5 text-center">
                  No credentials found
                </div>
              )}
            </div>
          </Card>
        );
      })}
    </div>
  );
};
