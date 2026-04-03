import "@observatory/style.css";

import { Metadata } from "next";
import Link from "next/link";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { PropsWithChildren } from "react";
import { ToastContainer } from "react-toastify";

import { AccountSignInPrompt } from "@/components/account/AccountSignInPrompt";
import { ObservatoryAnalyticsContext } from "@/components/analytics/ObservatoryAnalyticsContext";
import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";
import { CURRENT_TOS_VERSION } from "@/lib/tos";
import { loadUserById } from "@/lib/user";
import { AppProvider } from "@observatory-app/AppContext";
import { TopMenu } from "@observatory-app/TopMenu";
import { AutoRefreshProvider } from "@observatory/components/AutoRefreshProvider";
import { ResetErrorProvider } from "@observatory/components/ResetErrorContext";
import { ThemeProvider } from "@observatory/components/ThemeProvider";
import { config } from "@observatory/config";
import { RequestDebugPanel } from "@observatory/lib/debug/RequestDebugPanel";
import { Repo } from "@observatory/lib/repo";
import { getApiHeadersFromSession } from "@/observatory/auth/server";
import { ServerDebugDrain } from "@observatory/lib/debug/ServerDebugDrain";

const bodyClassName = "bg-background overflow-y-scroll";

async function getSessionUserId(): Promise<string | null> {
  try {
    const session = await auth();
    return session?.user?.id ?? null;
  } catch (error) {
    console.error("Failed to load Softmax Dashboard session", error);
    return null;
  }
}

export default async function RootLayout({ children }: PropsWithChildren) {
  const userId = await getSessionUserId();
  if (!userId) {
    return (
      <html lang="en" suppressHydrationWarning>
        <body className={bodyClassName}>
          <ThemeProvider>
            <div className="bg-background mx-auto flex min-h-screen flex-col items-center justify-center">
              <div className="mb-2 flex items-center gap-3">
                <img
                  src="/Assets/Softmax brand mark.svg"
                  alt=""
                  aria-hidden="true"
                  className="h-10 w-auto shrink-0"
                />
                <img
                  src="/Assets/softmax_wordmark.png"
                  alt="Softmax"
                  className="h-6 w-auto shrink-0 dark:[filter:brightness(0)_invert(1)]"
                />
              </div>
              <div className="max-w-lg p-6">
                <AccountSignInPrompt />
              </div>
            </div>
          </ThemeProvider>
        </body>
      </html>
    );
  }

  const dbUser = await prisma.user.findUnique({
    where: { id: userId },
    select: { tosVersion: true, profileCompleted: true },
  });

  if (!dbUser?.profileCompleted || dbUser.tosVersion !== CURRENT_TOS_VERSION) {
    return (
      <html lang="en" suppressHydrationWarning>
        <body className={bodyClassName}>
          <ThemeProvider>
            <div className="bg-background mx-auto flex min-h-screen flex-col items-center justify-center">
              <div className="mb-2 flex items-center gap-3">
                <img
                  src="/Assets/Softmax brand mark.svg"
                  alt=""
                  aria-hidden="true"
                  className="h-10 w-auto shrink-0"
                />
                <img
                  src="/Assets/softmax_wordmark.png"
                  alt="Softmax"
                  className="h-6 w-auto shrink-0 dark:[filter:brightness(0)_invert(1)]"
                />
              </div>
              <div className="max-w-lg p-6 text-center">
                <p className="text-foreground-muted mb-4">
                  Please complete your profile and accept the Terms of Service
                  to access the dashboard.
                </p>
                <Link
                  href="/account"
                  className="text-blue-500 underline hover:text-blue-400"
                >
                  Complete your profile
                </Link>
              </div>
            </div>
          </ThemeProvider>
        </body>
      </html>
    );
  }

  const user = await loadUserById(userId);
  if (!user?.email) {
    throw new Error(`User not found: ${userId}`);
  }
  const whoamiHeaders = await getApiHeadersFromSession();
  const whoamiRepo = new Repo(config.apiBaseUrl, whoamiHeaders);
  const observatoryUser = await whoamiRepo.whoami();

  return (
    <html lang="en" suppressHydrationWarning>
      <body className={bodyClassName}>
        <ThemeProvider>
          <NuqsAdapter>
            <AppProvider
              apiBaseUrl="/api/observatory"
              isSoftmaxTeamMember={user?.isSoftmaxTeamMember}
              isSoftmaxAdmin={observatoryUser.is_softmax_admin}
            >
              <ObservatoryAnalyticsContext
                userId={user.id}
                email={user.email}
                isActuallySoftmaxTeamMember={user.isSoftmaxTeamMember}
                isActuallySoftmaxAdmin={observatoryUser.is_softmax_admin}
              />
              <AutoRefreshProvider>
                <ResetErrorProvider>
                  <div className="flex min-h-screen min-w-0 flex-col font-sans">
                    <TopMenu
                      currentUser={user.email}
                      devMode={!!config.authToken}
                    />
                    <div className="bg-background min-w-0 flex-1">
                      {children}
                    </div>
                  </div>
                  <ServerDebugDrain />
                  <RequestDebugPanel />
                  <ToastContainer stacked />
                </ResetErrorProvider>
              </AutoRefreshProvider>
            </AppProvider>
          </NuqsAdapter>
        </ThemeProvider>
      </body>
    </html>
  );
}

export const metadata: Metadata = {
  title: "Softmax Dashboard",
};

// Opt out of all static rendering
export const dynamic = "force-dynamic";
