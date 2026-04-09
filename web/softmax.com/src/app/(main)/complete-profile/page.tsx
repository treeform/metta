import { redirect } from "next/navigation";

import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";
import { CURRENT_TOS_VERSION } from "@/lib/tos";

import { resolveRedirectUrl } from "../sign-in/redirectUrl";
import { CompleteProfileForm } from "./CompleteProfileForm";

const FONT_URL =
  "https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap";

export const metadata = {
  title: "Softmax - Complete Profile",
  description: "Complete your Softmax profile to continue.",
};

export default async function CompleteProfilePage({
  searchParams,
}: {
  searchParams: Promise<{
    redirect_url?: string | string[];
  }>;
}) {
  const params = await searchParams;
  const redirectUrl = resolveRedirectUrl(params.redirect_url);
  const session = await auth();

  if (!session?.user?.id) {
    redirect(`/sign-in?redirect_url=${encodeURIComponent(redirectUrl)}`);
  }

  const dbUser = await prisma.user.findUnique({
    where: { id: session.user.id },
    select: {
      name: true,
      email: true,
      institution: true,
      profileCompleted: true,
      tosVersion: true,
      consentServiceUpdates: true,
      consentMarketing: true,
    },
  });

  if (!dbUser) {
    redirect(`/sign-in?redirect_url=${encodeURIComponent(redirectUrl)}`);
  }

  if (dbUser.profileCompleted && dbUser.tosVersion === CURRENT_TOS_VERSION) {
    redirect(redirectUrl);
  }

  const discordEnabled = !!(
    process.env.DISCORD_CLIENT_ID && process.env.DISCORD_CLIENT_SECRET
  );
  const discordAccount = await prisma.account.findFirst({
    where: { userId: session.user.id, provider: "discord" },
    select: { providerAccountId: true },
  });
  const callbackUrl = `/complete-profile?redirect_url=${encodeURIComponent(redirectUrl)}`;

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-16">
      <style>{`@import url('${FONT_URL}');`}</style>
      <div className="w-full max-w-2xl space-y-8 rounded-3xl border border-softblue-900/10 bg-white/90 p-8 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <header className="space-y-3 text-center">
          <h1
            style={{
              display: "inline-block",
              font: "700 30px/38px 'Merriweather Sans', sans-serif",
              color: "black",
              paddingBottom: "0.1em",
              background: "url('/Assets/ul.svg') no-repeat bottom / 100% 0.5em",
            }}
          >
            Complete your profile
          </h1>
        </header>
        <CompleteProfileForm
          callbackUrl={callbackUrl}
          discordEnabled={discordEnabled}
          discordUserId={discordAccount?.providerAccountId}
          redirectUrl={redirectUrl}
          user={{
            name: dbUser.name ?? session.user.name ?? "",
            email: dbUser.email ?? session.user.email ?? "",
            institution: dbUser.institution ?? "",
            tosVersion: dbUser.tosVersion,
            consentServiceUpdates: dbUser.consentServiceUpdates ?? false,
            consentMarketing: dbUser.consentMarketing ?? false,
          }}
        />
      </div>
    </main>
  );
}
