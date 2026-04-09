"use client";

import { FormEvent, useState } from "react";
import { signIn } from "next-auth/react";

import { DISCORD_INVITE_URL } from "@/lib/constants";
import { CURRENT_TOS_VERSION } from "@/lib/tos";

type CompleteProfileFormProps = {
  callbackUrl: string;
  redirectUrl: string;
  discordEnabled: boolean;
  discordUserId?: string | null;
  user: {
    name: string;
    email: string;
    institution: string;
    tosVersion: string | null;
    consentServiceUpdates: boolean;
    consentMarketing: boolean;
  };
};

type ProfileResponse = {
  user: {
    profileCompleted: boolean;
    name: string | null;
    email: string | null;
    institution: string | null;
    tosVersion: string | null;
    consentServiceUpdates: boolean;
    consentMarketing: boolean;
  };
};

export function CompleteProfileForm({
  callbackUrl,
  redirectUrl,
  discordEnabled,
  discordUserId,
  user,
}: CompleteProfileFormProps) {
  const [name, setName] = useState(user.name);
  const [email, setEmail] = useState(user.email);
  const [institution, setInstitution] = useState(user.institution);
  const [hasAcceptedTos, setHasAcceptedTos] = useState(
    user.tosVersion === CURRENT_TOS_VERSION,
  );
  const [consentServiceUpdates, setConsentServiceUpdates] = useState(
    user.consentServiceUpdates,
  );
  const [consentMarketing, setConsentMarketing] = useState(
    user.consentMarketing,
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const needsReConsent =
    user.tosVersion !== null && user.tosVersion !== CURRENT_TOS_VERSION;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);

    try {
      const response = await fetch("/api/user", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          name,
          email,
          institution,
          hasAcceptedTos,
          consentServiceUpdates,
          consentMarketing,
        }),
      });

      if (!response.ok) {
        const data = (await response.json().catch(() => null)) as {
          error?: string;
        } | null;
        setError(
          data?.error ?? "Unable to save your profile. Please try again.",
        );
        return;
      }

      const data = (await response.json()) as ProfileResponse;
      if (!data.user.profileCompleted) {
        setError("Please complete every required field and accept the Terms.");
        return;
      }

      window.location.assign(redirectUrl);
    } catch (submitError) {
      console.error("Failed to complete profile", submitError);
      setError("Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="space-y-6" onSubmit={handleSubmit}>
      {needsReConsent ? (
        <div className="rounded-xl border border-[#c9a825] bg-[#fef9e7] px-4 py-3 text-sm text-[#7a6c14]">
          We&apos;ve updated our Terms of Service. Please review and accept them
          to continue.
        </div>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-[#d9534f] bg-[#f9eaea] px-4 py-3 text-sm text-[#a94442]">
          {error}
        </div>
      ) : null}

      <section className="space-y-4">
        <label className="block space-y-2">
          <span
            className="text-base font-bold text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Name
          </span>
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="w-full rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900 ring-0 transition outline-none focus:border-softblue-400"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
            autoComplete="name"
            required
          />
        </label>

        <label className="block space-y-2">
          <span
            className="text-base font-bold text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Email
          </span>
          <input
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="w-full rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900 ring-0 transition outline-none focus:border-softblue-400"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
            autoComplete="email"
            type="email"
            required
          />
        </label>

        <label className="block space-y-2">
          <span
            className="text-base font-bold text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Institution
          </span>
          <input
            value={institution}
            onChange={(event) => setInstitution(event.target.value)}
            className="w-full rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900 ring-0 transition outline-none focus:border-softblue-400"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
            autoComplete="organization"
            required
          />
        </label>

        {(discordEnabled || discordUserId) && (
          <div className="space-y-2">
            <h2
              className="text-base font-bold text-softblue-900"
              style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
            >
              Linked accounts
            </h2>
            {discordUserId ? (
              <div
                className="space-y-2 rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900"
                style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
              >
                <a
                  href={`https://discord.com/users/${discordUserId}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ias-link inline-flex items-center gap-2"
                >
                  Discord
                </a>
                <p className="text-softblue-700">
                  To receive notifications,{" "}
                  <a
                    href={DISCORD_INVITE_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="ias-link"
                  >
                    join our Discord server
                  </a>
                  .
                </p>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => {
                  void signIn("discord", { callbackUrl });
                }}
                className="hover:bg-softblue-50 inline-flex w-full cursor-pointer items-center justify-center rounded-lg border-2 border-softblue-900 bg-white px-6 py-[0.6rem] text-sm font-semibold tracking-[0.06em] text-softblue-900 uppercase transition-all duration-150 ease-in-out hover:-translate-y-px hover:shadow-button"
              >
                Link Discord
              </button>
            )}
          </div>
        )}

        <div className="space-y-1">
          <h2
            className="text-base font-bold text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Required
          </h2>
          <label
            className="flex cursor-pointer items-start gap-3 rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            <input
              checked={hasAcceptedTos}
              onChange={(event) => setHasAcceptedTos(event.target.checked)}
              type="checkbox"
              className="mt-1"
              required
            />
            <span>
              I accept the{" "}
              <a
                href="/terms"
                target="_blank"
                rel="noopener noreferrer"
                className="ias-link"
              >
                Terms of Service
              </a>{" "}
              and understand they apply to my Softmax account.
            </span>
          </label>
        </div>
      </section>

      <section className="space-y-2">
        <div className="mt-4 space-y-1">
          <h2
            className="text-base font-bold text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Optional
          </h2>
          <label
            className="flex cursor-pointer items-start gap-3 rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            <input
              checked={consentServiceUpdates}
              onChange={(event) =>
                setConsentServiceUpdates(event.target.checked)
              }
              type="checkbox"
              className="mt-1"
            />
            <span>Email me about important product and service updates.</span>
          </label>
        </div>

        <label
          className="flex cursor-pointer items-start gap-3 rounded-xl border border-softblue-300 bg-white px-4 py-3 text-sm text-softblue-900"
          style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
        >
          <input
            checked={consentMarketing}
            onChange={(event) => setConsentMarketing(event.target.checked)}
            type="checkbox"
            className="mt-1"
          />
          <span>Email me about launches, events, and other announcements.</span>
        </label>
      </section>

      <button
        type="submit"
        disabled={submitting}
        className="inline-flex w-full cursor-pointer items-center justify-center rounded-lg border-2 border-softblue-900 bg-softblue-900 px-6 py-[0.6rem] text-sm font-semibold tracking-[0.06em] text-white uppercase transition-all duration-150 ease-in-out hover:-translate-y-px hover:bg-softblue-800 hover:shadow-button disabled:cursor-not-allowed disabled:opacity-70"
      >
        {submitting ? "Saving..." : "Complete profile"}
      </button>
    </form>
  );
}
