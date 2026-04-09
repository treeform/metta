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
import { formatDate, formatRelativeTime } from "@observatory/utils/datetime";

import { DeleteUserCredentialButton } from "./DeleteUserCredentialButton";

function formatAccessMode(accessMode: string): string {
  return accessMode === "inherit_owner"
    ? "Inherited owner (legacy)"
    : "External";
}

function formatScopes(scopes: string[]): string {
  return scopes.length === 0 ? "read-only" : scopes.join(", ");
}

export const UserCredentialsTable = async () => {
  const repo = await getRepo();
  const credentials = await repo.listUserCredentials();

  return (
    <div className="overflow-x-auto">
      <ServerDebugDrain />
      <Table>
        <TableHeader>
          <TH className="w-3/12">Name</TH>
          <TH className="w-2/12">Access</TH>
          <TH className="w-2/12">Scopes</TH>
          <TH className="w-2/12">Token Preview</TH>
          <TH className="w-2/12">Created</TH>
          <TH className="w-1/12">Actions</TH>
        </TableHeader>
        <TableBody>
          {credentials.map((credential) => (
            <TR key={credential.id}>
              <TD className="align-middle font-medium">{credential.name}</TD>
              <TD className="align-middle">
                <span className="text-foreground-muted text-sm">
                  {formatAccessMode(credential.access_mode)}
                </span>
              </TD>
              <TD className="align-middle">
                <span className="text-foreground-muted text-sm">
                  {formatScopes(credential.scopes)}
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
                <DeleteUserCredentialButton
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
          No user credentials found
        </div>
      )}
    </div>
  );
};
