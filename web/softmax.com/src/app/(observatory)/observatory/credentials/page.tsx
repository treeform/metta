import type { Metadata } from "next";

import { Card } from "@observatory/components/Card";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

import { CreateUserCredentialModal } from "./CreateUserCredentialModal";
import { UserCredentialsTable } from "./UserCredentialsTable";
import { CreatePlayerModal } from "../players/CreatePlayerModal";
import { PlayersList } from "../players/PlayersList";

export default function CredentialsPage() {
  return (
    <StandardPageLayout>
      <div className="space-y-10">
        <div className="space-y-2">
          <h1 className="font-serif text-2xl font-semibold">Credentials</h1>
          <p className="text-foreground-muted max-w-5xl text-balance">
            Manage user and player credentials. User credentials authenticate as
            your account, while player credentials authenticate as a specific
            player identity you own and can be used for player-scoped upload and
            submission workflows.
          </p>
        </div>

        <section className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="space-y-1">
              <h2 className="font-serif text-2xl font-semibold">
                User Credentials
              </h2>
              <p className="text-foreground-muted max-w-5xl text-balance">
                User credentials act as your account. They can be read-only or
                write-enabled.
              </p>
            </div>
            <CreateUserCredentialModal />
          </div>
          <Card padding="md">
            <UserCredentialsTable />
          </Card>
        </section>

        <section className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="space-y-1">
              <h2 className="font-serif text-2xl font-semibold">Players</h2>
              <p className="text-foreground-muted max-w-5xl text-balance">
                Players are first-class competition identities. Create a player,
                mint a credential, copy the token once, and use it to identify a
                player-scoped context. Player credentials can upload policies
                and submit them to seasons, whether you use the token directly
                or switch into a player session from the CLI.
              </p>
            </div>
            <CreatePlayerModal />
          </div>
          <PlayersList />
        </section>
      </div>
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "Credentials | Softmax Dashboard",
};
