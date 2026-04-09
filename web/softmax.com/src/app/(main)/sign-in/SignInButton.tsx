"use client";

import { signIn } from "next-auth/react";

type SignInButtonProps = {
  redirectUrl: string;
};

export function SignInButton({ redirectUrl }: SignInButtonProps) {
  return (
    <button
      type="button"
      onClick={() => {
        void signIn("github", { callbackUrl: redirectUrl });
      }}
      className="inline-flex w-full cursor-pointer items-center justify-center rounded-lg border-2 border-softblue-900 bg-softblue-900 px-6 py-[0.6rem] text-sm font-semibold tracking-[0.06em] text-white uppercase transition-all duration-150 ease-in-out hover:-translate-y-px hover:bg-softblue-800 hover:shadow-button"
    >
      Sign in with GitHub
    </button>
  );
}
