import "@observatory/style.css";

import { Metadata } from "next";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { PropsWithChildren, Suspense } from "react";
import { ToastContainer } from "react-toastify";

import { ObservatoryAnalyticsContext } from "@/components/analytics/ObservatoryAnalyticsContext";
import { FeedbackBootstrap } from "@/feedback/FeedbackBootstrap";
import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";
import { CURRENT_TOS_VERSION } from "@/lib/tos";
import { loadUserById } from "@/lib/user";
import { AppProvider } from "@observatory-app/AppContext";
import { TopMenu } from "@observatory-app/TopMenu";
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
  if (!userId)
    throw new Error("Observatory layout requires authenticated user");

  const dbUser = await prisma.user.findUnique({
    where: { id: userId },
    select: { tosVersion: true, profileCompleted: true },
  });

  if (!dbUser?.profileCompleted || dbUser.tosVersion !== CURRENT_TOS_VERSION) {
    throw new Error("Observatory layout requires completed profile");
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
      <head>
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap"
        />
      </head>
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
              <ResetErrorProvider>
                <div className="flex min-h-screen min-w-0 flex-col font-sans">
                  <TopMenu
                    currentUser={user.email}
                    devMode={!!config.authToken}
                  />
                  <div className="bg-background min-w-0 flex-1">{children}</div>
                </div>
                <Suspense fallback={null}>
                  <FeedbackBootstrap />
                </Suspense>
                <ServerDebugDrain />
                <RequestDebugPanel />
                <ToastContainer stacked />
              </ResetErrorProvider>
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
