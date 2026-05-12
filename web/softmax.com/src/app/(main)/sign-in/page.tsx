import { redirect } from "next/navigation";

import { auth } from "@/lib/auth";

import { resolveRedirectUrl } from "./redirectUrl";
import { SignInButton } from "./SignInButton";

const FONT_URL =
  "https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap";

export const metadata = {
  title: "Softmax - Sign In",
  description: "Sign in to continue to Softmax.",
};

export default async function SignInPage({
  searchParams,
}: {
  searchParams: Promise<{
    redirect_url?: string | string[];
  }>;
}) {
  const params = await searchParams;
  const redirectUrl = resolveRedirectUrl(params.redirect_url);
  const session = await auth();

  if (session?.user?.id) {
    redirect(redirectUrl);
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-16">
      <style>{`@import url('${FONT_URL}');`}</style>
      <div className="w-full max-w-lg space-y-8 rounded-3xl border border-softblue-900/10 bg-white/90 p-8 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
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
            Sign in
          </h1>
          <p
            className="text-sm text-softblue-400"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Sign in with GitHub to access the Softmax Dashboard.
          </p>
        </header>
        <SignInButton redirectUrl={redirectUrl} />
      </div>
    </main>
  );
}
