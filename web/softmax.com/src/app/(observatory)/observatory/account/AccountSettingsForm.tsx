"use client";

import { FormEvent, useState } from "react";
import { signIn } from "next-auth/react";
import { useRouter } from "next/navigation";

import { DISCORD_INVITE_URL } from "@/lib/constants";
import { CURRENT_TOS_VERSION } from "@/lib/tos";
import { Button } from "@observatory/components/Button";
import { Card } from "@observatory/components/Card";

import { AvatarUpload } from "./AvatarUpload";

type AccountSettingsFormProps = {
  discordEnabled: boolean;
  discordUserId?: string | null;
  user: {
    name: string;
    email: string;
    image: string | null;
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

export function AccountSettingsForm({
  discordEnabled,
  discordUserId,
  user,
}: AccountSettingsFormProps) {
  const router = useRouter();
  const [name, setName] = useState(user.name);
  const [email, setEmail] = useState(user.email);
  const [institution, setInstitution] = useState(user.institution);
  const [consentServiceUpdates, setConsentServiceUpdates] = useState(
    user.consentServiceUpdates,
  );
  const [consentMarketing, setConsentMarketing] = useState(
    user.consentMarketing,
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const needsReConsent =
    user.tosVersion !== null && user.tosVersion !== CURRENT_TOS_VERSION;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    setSaved(false);

    try {
      const response = await fetch("/api/user", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          name,
          email,
          institution,
          hasAcceptedTos: user.tosVersion === CURRENT_TOS_VERSION,
          consentServiceUpdates,
          consentMarketing,
        }),
      });

      if (!response.ok) {
        const data = (await response.json().catch(() => null)) as {
          error?: string;
        } | null;
        setError(data?.error ?? "Unable to save account settings.");
        return;
      }

      const data = (await response.json()) as ProfileResponse;
      setName(data.user.name ?? "");
      setEmail(data.user.email ?? "");
      setInstitution(data.user.institution ?? "");
      setConsentServiceUpdates(data.user.consentServiceUpdates);
      setConsentMarketing(data.user.consentMarketing);
      setSaved(true);
      router.refresh();
    } catch (submitError) {
      console.error("Failed to update account settings", submitError);
      setError("Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="space-y-6" onSubmit={handleSubmit}>
      {needsReConsent ? (
        <div className="border-border-strong bg-surface-alt text-foreground rounded-lg border px-4 py-3 text-sm">
          Your Terms of Service acceptance is out of date. Re-acceptance will
          happen in the dedicated completion flow before protected areas load.
        </div>
      ) : null}

      {error ? (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      ) : null}

      {saved ? (
        <div className="rounded-lg border border-green-500/40 bg-green-500/10 px-4 py-3 text-sm text-green-700 dark:text-green-300">
          Account settings saved.
        </div>
      ) : null}

      <Card padding="md">
        <div className="space-y-5">
          <h2 className="text-foreground font-serif text-2xl font-semibold">
            About You
          </h2>

          <AvatarUpload currentImage={user.image} userName={user.name} />

          <label className="block space-y-2">
            <span className="text-foreground text-sm font-medium">Name</span>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="border-border-strong bg-surface text-foreground focus:border-accent focus:ring-accent-soft w-full rounded-md border px-3 py-2 text-sm outline-none focus:ring-2"
              autoComplete="name"
              required
            />
          </label>

          <label className="block space-y-2">
            <span className="text-foreground text-sm font-medium">Email</span>
            <input
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="border-border-strong bg-surface text-foreground focus:border-accent focus:ring-accent-soft w-full rounded-md border px-3 py-2 text-sm outline-none focus:ring-2"
              autoComplete="email"
              type="email"
              required
            />
          </label>

          <label className="block space-y-2">
            <span className="text-foreground text-sm font-medium">
              Institution
            </span>
            <input
              value={institution}
              onChange={(event) => setInstitution(event.target.value)}
              className="border-border-strong bg-surface text-foreground focus:border-accent focus:ring-accent-soft w-full rounded-md border px-3 py-2 text-sm outline-none focus:ring-2"
              autoComplete="organization"
              required
            />
          </label>
        </div>
      </Card>

      <Card padding="md">
        <div className="space-y-5">
          <h2 className="text-foreground font-serif text-2xl font-semibold">
            Communication Preferences
          </h2>

          <label className="border-border-strong bg-surface text-foreground flex items-start gap-3 rounded-md border px-3 py-3 text-sm">
            <input
              checked={consentServiceUpdates}
              onChange={(event) =>
                setConsentServiceUpdates(event.target.checked)
              }
              type="checkbox"
              className="mt-1"
            />
            <div className="space-y-1">
              <div className="font-medium">Service updates</div>
              <div className="text-foreground-muted">
                Email me about important product and service updates.
              </div>
            </div>
          </label>

          <label className="border-border-strong bg-surface text-foreground flex items-start gap-3 rounded-md border px-3 py-3 text-sm">
            <input
              checked={consentMarketing}
              onChange={(event) => setConsentMarketing(event.target.checked)}
              type="checkbox"
              className="mt-1"
            />
            <div className="space-y-1">
              <div className="font-medium">Announcements</div>
              <div className="text-foreground-muted">
                Email me about launches, events, and announcements.
              </div>
            </div>
          </label>
        </div>
      </Card>

      {(discordEnabled || discordUserId) && (
        <Card padding="md">
          <div className="space-y-4">
            <h2 className="text-foreground font-serif text-2xl font-semibold">
              Linked Accounts
            </h2>

            {discordUserId ? (
              <div className="space-y-2 text-sm">
                <a
                  href={`https://discord.com/users/${discordUserId}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-accent-strong hover:text-accent inline-flex items-center gap-2 underline"
                >
                  Discord
                </a>
                <p className="text-foreground-muted">
                  To receive notifications,{" "}
                  <a
                    href={DISCORD_INVITE_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-accent-strong hover:text-accent underline"
                  >
                    join our Discord server
                  </a>
                  .
                </p>
              </div>
            ) : (
              <div className="flex justify-start">
                <Button
                  type="button"
                  theme="secondary"
                  size="md"
                  onClick={() => {
                    void signIn("discord", {
                      callbackUrl: "/observatory/account",
                    });
                  }}
                >
                  Link Discord
                </Button>
              </div>
            )}
          </div>
        </Card>
      )}

      <div className="flex justify-end">
        <Button type="submit" theme="primary" size="md" disabled={submitting}>
          {submitting ? "Saving..." : "Save settings"}
        </Button>
      </div>
    </form>
  );
}
