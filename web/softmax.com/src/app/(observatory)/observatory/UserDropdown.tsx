"use client";
import { useRouter } from "next/navigation";
import { FC, use } from "react";

import {
  captureAnalyticsEvent,
  performTrackedSignOut,
} from "@/lib/analytics/client";
import { ANALYTICS_EVENTS } from "@/lib/analytics/events";
import { ANALYTICS_SOURCES } from "@/lib/analytics/sources";
import { AppContext } from "@observatory-app/AppContext";
import {
  Dropdown,
  DropdownMenu,
  DropdownMenuItem,
} from "@observatory/components/Dropdown";
import { useDebugPanelVisible } from "@observatory/lib/debug/useDebugPanelVisible";
import { serviceAccountsRoute } from "@observatory/lib/routes";

export const AccountIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <circle cx="10" cy="6.25" r="2.75" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M4.5 15.75c.9-2.72 3-4.25 5.5-4.25s4.6 1.53 5.5 4.25"
    />
  </svg>
);

const AccountMenuActions: FC<{
  currentUser: string;
  devMode: boolean;
  close?: () => void;
}> = ({ currentUser, devMode, close }) => {
  const router = useRouter();
  const { isVisible: debugPanelVisible, toggle: toggleDebugPanel } =
    useDebugPanelVisible();
  const { isActuallySoftmaxTeamMember, actAsExternal, toggleActAsExternal } =
    use(AppContext);

  return (
    <>
      <div className="border-border-strong border-b px-3 py-2">
        <div className="text-foreground-muted text-sm leading-tight break-all">
          {currentUser}
        </div>
        {isActuallySoftmaxTeamMember && actAsExternal && (
          <div className="pt-1 text-xs text-amber-700 dark:text-amber-400">
            Acting as: External
          </div>
        )}
      </div>
      {isActuallySoftmaxTeamMember && (
        <>
          <DropdownMenuItem
            title={
              actAsExternal ? "Act as Softmax user" : "Act as external user"
            }
            onClick={() => {
              captureAnalyticsEvent(
                actAsExternal
                  ? ANALYTICS_EVENTS.observatoryNavbarActAsSoftmaxClicked
                  : ANALYTICS_EVENTS.observatoryNavbarActAsExternalClicked,
                { source: ANALYTICS_SOURCES.observatoryNavbar },
              );
              toggleActAsExternal();
              close?.();
              router.refresh();
            }}
          />
        </>
      )}
      <DropdownMenuItem
        title={
          debugPanelVisible
            ? "Hide API requests panel"
            : "Show API requests panel"
        }
        onClick={() => {
          toggleDebugPanel();
          close?.();
        }}
      />
      {isActuallySoftmaxTeamMember && !actAsExternal && (
        <DropdownMenuItem
          title="Service Accounts"
          onClick={() => {
            router.push(serviceAccountsRoute());
            close?.();
          }}
        />
      )}
      <DropdownMenuItem
        title="Account Settings"
        onClick={() => {
          router.push("/account");
          close?.();
        }}
      />
      {devMode ? (
        <div className="text-foreground-subtle max-w-48 px-3 py-2 text-xs">
          Auth is set via DEV_AUTH_TOKEN. Sign out is not available in dev mode.
        </div>
      ) : (
        <DropdownMenuItem
          title="Sign out"
          onClick={() => {
            close?.();
            performTrackedSignOut({
              event: ANALYTICS_EVENTS.observatoryNavbarSignOutClicked,
              properties: {
                source: ANALYTICS_SOURCES.observatoryNavbar,
              },
            });
          }}
        />
      )}
    </>
  );
};

export const UserDropdown: FC<{
  currentUser: string;
  devMode: boolean;
  variant?: "icon" | "full";
}> = ({ currentUser, devMode, variant = "icon" }) => {
  return (
    <Dropdown
      render={({ close }) => (
        <DropdownMenu>
          <AccountMenuActions
            currentUser={currentUser}
            devMode={devMode}
            close={close}
          />
        </DropdownMenu>
      )}
    >
      <button
        type="button"
        aria-label={variant === "icon" ? "Account" : "Manage account"}
        title={variant === "icon" ? "Account" : "Manage account"}
        className={
          variant === "icon"
            ? "text-foreground-muted hover:text-foreground border-border-strong bg-background inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border p-0 transition-colors"
            : "text-foreground hover:text-foreground border-border-strong bg-surface inline-flex w-full cursor-pointer items-center justify-between rounded-xl border px-3 py-2 text-sm font-medium transition-colors"
        }
        data-testid="user-dropdown-trigger"
      >
        {variant === "icon" ? (
          <AccountIcon />
        ) : (
          <>
            <span className="inline-flex items-center gap-2">
              <AccountIcon />
              <span>Manage account</span>
            </span>
            <span className="text-foreground-muted text-xs">Menu</span>
          </>
        )}
      </button>
    </Dropdown>
  );
};
