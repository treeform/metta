import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";

import { AccountSettingsForm } from "./AccountSettingsForm";

export const metadata = {
  title: "Softmax Dashboard - Account",
};

export default async function ObservatoryAccountPage() {
  const session = await auth();
  if (!session?.user?.id) {
    throw new Error("Observatory account page requires authenticated user");
  }

  const user = await prisma.user.findUnique({
    where: { id: session.user.id },
    select: {
      name: true,
      email: true,
      image: true,
      institution: true,
      tosVersion: true,
      consentServiceUpdates: true,
      consentMarketing: true,
    },
  });

  if (!user) {
    throw new Error(`User not found: ${session.user.id}`);
  }

  const discordEnabled = !!(
    process.env.DISCORD_CLIENT_ID && process.env.DISCORD_CLIENT_SECRET
  );
  const discordAccount = await prisma.account.findFirst({
    where: { userId: session.user.id, provider: "discord" },
    select: { providerAccountId: true },
  });

  return (
    <StandardPageLayout>
      <div className="max-w-3xl space-y-6">
        <header>
          <h1 className="m-0 font-serif">Account Settings</h1>
        </header>
        <AccountSettingsForm
          discordEnabled={discordEnabled}
          discordUserId={discordAccount?.providerAccountId}
          user={{
            name: user.name ?? session.user.name ?? "",
            email: user.email ?? session.user.email ?? "",
            image: user.image ?? null,
            institution: user.institution ?? "",
            tosVersion: user.tosVersion,
            consentServiceUpdates: user.consentServiceUpdates ?? false,
            consentMarketing: user.consentMarketing ?? false,
          }}
        />
      </div>
    </StandardPageLayout>
  );
}
