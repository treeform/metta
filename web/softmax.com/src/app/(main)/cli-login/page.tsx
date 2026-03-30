import crypto from "crypto";
import { headers } from "next/headers";
import { redirect } from "next/navigation";

import { AccountCard } from "@/components/account/AccountCard";
import { AccountSignInPrompt } from "@/components/account/AccountSignInPrompt";
import { ANALYTICS_EVENTS } from "@/lib/analytics/events";
import { ANALYTICS_SOURCES } from "@/lib/analytics/sources";
import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";
import { captureServerAnalyticsEvent } from "@/lib/analytics/server";

import { getCliCallbackState } from "./callback";

export const dynamic = "force-dynamic";

function CliLoginErrorCard() {
  return (
    <main className="flex min-h-screen flex-col items-center px-4 py-16">
      <div className="w-full max-w-xl space-y-6 rounded-3xl border border-softblue-900/10 bg-white/90 p-8 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <h1 className="text-3xl font-semibold lowercase">invalid callback</h1>
        <p className="text-sm text-[#4a5f8c]">
          This cogames sign-in link includes a callback target that we do not
          allow.
        </p>
        <p className="text-sm text-[#4a5f8c]">
          Run <code>cogames login</code> again to get a fresh sign-in URL.
        </p>
      </div>
    </main>
  );
}

export default async function CliLoginPage({
  searchParams,
}: {
  searchParams: Promise<{
    [key: string]: string | string[] | undefined;
  }>;
}) {
  const params = await searchParams;
  const callbackParam = params.callback;
  const callbackValue = Array.isArray(callbackParam)
    ? callbackParam[0]
    : callbackParam;
  const { callback, hasInvalidCallback } = getCliCallbackState(callbackValue);
  const callbackOrigin = (() => {
    if (!callback) {
      return null;
    }

    try {
      return new URL(callback).origin;
    } catch {
      return null;
    }
  })();

  if (hasInvalidCallback) {
    return <CliLoginErrorCard />;
  }

  const session = await auth();

  if (!session?.user?.id) {
    return (
      <main className="flex min-h-screen flex-col items-center px-4 py-16">
        <div className="w-full max-w-lg space-y-8">
          <header className="space-y-3 text-center">
            <h1 className="text-3xl font-semibold lowercase">
              sign in to continue
            </h1>
            <p className="text-sm text-[#4a5f8c]">
              After sign-in, we&apos;ll show the auth token you can paste into
              your terminal.
            </p>
          </header>
          <AccountSignInPrompt />
        </div>
      </main>
    );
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

  if (dbUser?.profileCompleted) {
    const headerStore = await headers();
    const token = crypto.randomBytes(32).toString("base64url");
    const tokenHash = crypto.createHash("sha256").update(token).digest("hex");
    const expirationTime = new Date();
    expirationTime.setDate(expirationTime.getDate() + 365);

    await prisma.machineToken.create({
      data: {
        userId: session.user.id,
        name: "CLI Token",
        tokenHash,
        expirationTime,
      },
    });

    await captureServerAnalyticsEvent({
      requestHeaders: headerStore,
      distinctId: session.user.id,
      event: ANALYTICS_EVENTS.apiCliLoginTokenIssued,
      properties: {
        callback_present: !!callback,
        callback_origin: callbackOrigin,
        source: ANALYTICS_SOURCES.api,
      },
    });

    const completionUrl = new URL("/cli-login/complete", "https://softmax.com");
    completionUrl.searchParams.set("token", token);
    if (callback) {
      completionUrl.searchParams.set("callback", callback);
    }
    redirect(`${completionUrl.pathname}${completionUrl.search}`);
  }

  const hydratedUser = {
    name: dbUser?.name ?? session.user.name ?? "",
    email: dbUser?.email ?? session.user.email ?? "",
    institution: dbUser?.institution ?? "",
    profileCompleted: dbUser?.profileCompleted ?? false,
    tosVersion: dbUser?.tosVersion ?? null,
    consentServiceUpdates: dbUser?.consentServiceUpdates ?? false,
    consentMarketing: dbUser?.consentMarketing ?? false,
  };

  return (
    <div className="min-h-screen bg-[#fffdf4] text-[#0e2758]">
      <main className="flex flex-col items-center px-4 py-16">
        <div className="w-full max-w-xl space-y-8">
          <header className="space-y-3 text-center">
            <h1 className="text-3xl font-semibold lowercase">
              complete your profile
            </h1>
            <p className="text-sm text-[#4a5f8c]">
              Fill in the details below. We&apos;ll finish signing you in once
              everything is complete.
            </p>
          </header>
          <AccountCard user={hydratedUser} />
          <p className="text-center text-xs text-[#4a5f8c]">
            Keep this window open. Once your profile is complete, we&apos;ll
            show the auth token you can paste into your terminal.
          </p>
        </div>
      </main>
    </div>
  );
}
