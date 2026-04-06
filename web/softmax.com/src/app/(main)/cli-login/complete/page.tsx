import { headers } from "next/headers";

import { getCliCallbackState } from "../callback";

import { CliLoginCompleteClient } from "./CliLoginCompleteClient";

export const dynamic = "force-dynamic";

function CliLoginCompleteErrorPage() {
  return (
    <div className="min-h-screen bg-[#fffdf4] text-[#0e2758]">
      <main className="flex flex-col items-center px-4 py-16">
        <div className="w-full max-w-xl space-y-6 rounded-3xl border border-softblue-900/10 bg-white/90 p-8 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
          <h1 className="text-3xl font-semibold lowercase">
            unable to finish login
          </h1>
          <p className="text-sm text-[#4a5f8c]">
            This completion link is missing the information needed to finish
            softmax CLI login.
          </p>
          <p className="text-sm text-[#4a5f8c]">
            Start again from <code>softmax login</code> to get a fresh sign-in
            URL and token.
          </p>
        </div>
      </main>
    </div>
  );
}

function CliLoginInvalidCallbackPage() {
  return (
    <div className="min-h-screen bg-[#fffdf4] text-[#0e2758]">
      <main className="flex flex-col items-center px-4 py-16">
        <div className="w-full max-w-xl space-y-6 rounded-3xl border border-softblue-900/10 bg-white/90 p-8 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
          <h1 className="text-3xl font-semibold lowercase">invalid callback</h1>
          <p className="text-sm text-[#4a5f8c]">
            This softmax CLI sign-in link includes a callback target that we do
            not allow.
          </p>
          <p className="text-sm text-[#4a5f8c]">
            Run <code>softmax login</code> again to get a fresh sign-in URL.
          </p>
        </div>
      </main>
    </div>
  );
}

export default async function CliLoginCompletePage({
  searchParams,
}: {
  searchParams: Promise<{
    [key: string]: string | string[] | undefined;
  }>;
}) {
  const params = await searchParams;
  const headerStore = await headers();
  const host =
    headerStore.get("x-forwarded-host") ??
    headerStore.get("host") ??
    "softmax.com";
  const protocol = headerStore.get("x-forwarded-proto") ?? "https";
  const loginServer = new URL("/api", `${protocol}://${host}`).toString();
  const callbackParam = Array.isArray(params.callback)
    ? params.callback[0]
    : params.callback;
  const tokenParam = Array.isArray(params.token)
    ? params.token[0]
    : params.token;
  const token = tokenParam ?? "";

  if (!token) {
    return <CliLoginCompleteErrorPage />;
  }

  const { callback, hasInvalidCallback } = getCliCallbackState(callbackParam);

  if (hasInvalidCallback) {
    return <CliLoginInvalidCallbackPage />;
  }

  return (
    <div className="min-h-screen bg-[#fffdf4] text-[#0e2758]">
      <main className="flex flex-col items-center px-4 py-16">
        <div className="w-full max-w-2xl">
          <CliLoginCompleteClient
            callback={callback}
            loginServer={loginServer}
            token={token}
          />
        </div>
      </main>
    </div>
  );
}
