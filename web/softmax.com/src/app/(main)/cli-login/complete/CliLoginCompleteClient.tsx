"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/Button";
import { TrackedButton } from "@/components/analytics/TrackedButton";
import { ANALYTICS_EVENTS } from "@/lib/analytics/events";
import { ANALYTICS_SOURCES } from "@/lib/analytics/sources";

const DEFAULT_COGAMES_LOGIN_SERVER = "https://softmax.com/api";

type Props = {
  callback: string | null;
  loginServer: string;
  token: string;
};

type AutoFinishState = "idle" | "succeeded" | "failed";

export function CliLoginCompleteClient({
  callback,
  loginServer,
  token,
}: Props) {
  const [copiedToken, setCopiedToken] = useState(false);
  const [copiedCommand, setCopiedCommand] = useState(false);
  const [autoFinishState, setAutoFinishState] =
    useState<AutoFinishState>("idle");

  const callbackUrl = useMemo(() => {
    if (!callback) {
      return null;
    }
    const url = new URL(callback);
    url.searchParams.set("token", token);
    return url.toString();
  }, [callback, token]);

  const command = useMemo(
    () =>
      loginServer === DEFAULT_COGAMES_LOGIN_SERVER
        ? `cogames auth set-token '${token}'`
        : `cogames auth set-token '${token}' --login-server '${loginServer}'`,
    [loginServer, token],
  );

  useEffect(() => {
    if (!callbackUrl) {
      return;
    }

    void fetch(callbackUrl, {
      method: "GET",
      cache: "no-store",
    })
      .then((response) => {
        if (response.ok) {
          setAutoFinishState("succeeded");
          return;
        }
        setAutoFinishState("failed");
      })
      .catch(() => {
        setAutoFinishState("failed");
      });
  }, [callbackUrl]);

  useEffect(() => {
    if (!copiedToken) {
      return;
    }
    const timeoutId = window.setTimeout(() => setCopiedToken(false), 1800);
    return () => window.clearTimeout(timeoutId);
  }, [copiedToken]);

  useEffect(() => {
    if (!copiedCommand) {
      return;
    }
    const timeoutId = window.setTimeout(() => setCopiedCommand(false), 1800);
    return () => window.clearTimeout(timeoutId);
  }, [copiedCommand]);

  const copyToken = () => {
    void navigator.clipboard.writeText(token).then(() => {
      setCopiedToken(true);
    });
  };

  const copyCommand = () => {
    void navigator.clipboard.writeText(command).then(() => {
      setCopiedCommand(true);
    });
  };

  const closeWindow = () => {
    window.close();
  };

  return (
    <div className="space-y-8">
      <header className="space-y-3 text-center">
        {autoFinishState === "succeeded" ? (
          <>
            <h1 className="text-3xl font-semibold lowercase">
              authentication complete
            </h1>
            <p className="text-sm text-[#4a5f8c]">You can close this window.</p>
          </>
        ) : (
          <>
            <h1 className="text-3xl font-semibold lowercase">
              finish sign-in for cogames
            </h1>
            <p className="text-sm text-[#4a5f8c]">
              Copy this token into your terminal or give it to your agent.
            </p>
          </>
        )}
      </header>

      {autoFinishState !== "succeeded" ? (
        <section className="space-y-3 rounded-3xl border border-softblue-900/10 bg-white/90 p-6 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
          <code className="block overflow-x-auto rounded-2xl bg-[#f5f3eb] px-4 py-4 font-mono text-sm text-softblue-900">
            {token}
          </code>
          <div className="flex flex-wrap gap-3">
            <TrackedButton
              type="button"
              onClick={copyToken}
              theme="primary"
              analyticsEvent={ANALYTICS_EVENTS.cliLoginPageTokenCopied}
              analyticsProperties={{
                login_server: loginServer,
                source: ANALYTICS_SOURCES.cliLoginPage,
              }}
            >
              {copiedToken ? "copied token" : "copy token"}
            </TrackedButton>
          </div>
        </section>
      ) : null}

      {autoFinishState === "succeeded" ? (
        <section className="space-y-3 rounded-3xl border border-softblue-900/10 bg-white/90 p-6 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
          <div className="flex flex-wrap gap-3">
            <Button type="button" onClick={closeWindow} theme="primary">
              close window
            </Button>
          </div>
        </section>
      ) : null}

      <section className="space-y-3 rounded-3xl border border-softblue-900/10 bg-white/90 p-6 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <p className="text-sm text-[#4a5f8c]">
          If authentication did not work, run this command in your shell:
        </p>
        <code className="block overflow-x-auto rounded-2xl bg-[#f5f3eb] px-4 py-4 font-mono text-sm text-softblue-900">
          {command}
        </code>
        <div className="flex flex-wrap gap-3">
          <TrackedButton
            type="button"
            onClick={copyCommand}
            theme="primary"
            analyticsEvent={ANALYTICS_EVENTS.cliLoginPageAuthCommandCopied}
            analyticsProperties={{
              login_server: loginServer,
              source: ANALYTICS_SOURCES.cliLoginPage,
            }}
          >
            {copiedCommand ? "copied command" : "copy command"}
          </TrackedButton>
        </div>
      </section>
    </div>
  );
}
