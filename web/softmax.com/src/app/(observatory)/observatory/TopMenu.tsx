"use client";

import clsx from "clsx";
import Link from "next/link";
import { useTheme } from "next-themes";
import { usePathname, useRouter } from "next/navigation";
import {
  flip,
  offset,
  safePolygon,
  useFloating,
  useHover,
  useInteractions,
} from "@floating-ui/react";
import {
  FC,
  ComponentPropsWithoutRef,
  PropsWithChildren,
  ReactNode,
  use,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  captureAnalyticsEvent,
  performTrackedSignOut,
} from "@/lib/analytics/client";
import { ANALYTICS_EVENTS } from "@/lib/analytics/events";
import { ANALYTICS_SOURCES } from "@/lib/analytics/sources";
import { DISCORD_INVITE_URL } from "@/lib/constants";
import { AutoRefreshBadge } from "@observatory/components/AutoRefreshBadge";
import {
  Dropdown,
  DropdownMenu,
  DropdownMenuItem,
} from "@observatory/components/Dropdown";
import { Tooltip } from "@observatory/components/Tooltip";
import { ThemeToggle } from "@observatory/components/ThemeToggle";
import { useDebugPanelVisible } from "@observatory/lib/debug/useDebugPanelVisible";
import {
  adminUsersRoute,
  bardoRoute,
  bedrockUsageRoute,
  chatpropRoute,
  diagnoseRoute,
  episodeJobsRoute,
  homeRoute,
  leaderboardRoute,
  myPoliciesRoute,
  pantheonRoute,
  policiesRoute,
  profileRoute,
  serviceAccountsRoute,
  smartPlugsRoute,
  sqlQueryRoute,
  tournamentRoute,
  trainBoardRoute,
  universeRoute,
} from "@observatory/lib/routes";

import { AppContext } from "./AppContext";
import { AccountIcon, UserDropdown } from "./UserDropdown";

type MenuLinkItem = {
  href: string;
  isActive: boolean;
  label: string;
  icon?: ReactNode;
};

type MenuSection = {
  label: string;
  icon?: ReactNode;
  links: MenuLinkItem[];
};

const NavIcon: FC<PropsWithChildren> = ({ children }) => (
  <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center">
    {children}
  </span>
);

const HomeIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M3.5 8.5 10 3.75l6.5 4.75v7a.75.75 0 01-.75.75h-4v-4.5h-3.5v4.5h-4a.75.75 0 01-.75-.75v-7Z"
    />
  </svg>
);

const TrophyIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 4.25h8v2.5a4 4 0 0 1-8 0v-2.5Z"
    />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 5H4.75A1.75 1.75 0 0 0 3 6.75 3.25 3.25 0 0 0 6.25 10H7m7-5h1.25A1.75 1.75 0 0 1 17 6.75 3.25 3.25 0 0 1 13.75 10H13"
    />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M10 10v2.5m-2.5 3.25h5"
    />
  </svg>
);

const SoccerBallIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.5"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <circle cx="10" cy="10" r="6.5" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="m10 6.1 2.1 1.5-.8 2.45H8.7l-.8-2.45L10 6.1Z"
    />
    <path strokeLinecap="round" strokeLinejoin="round" d="m7.9 7.6-2.3.7" />
    <path strokeLinecap="round" strokeLinejoin="round" d="m12.1 7.6 2.3.7" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="m8.7 10.05-1.65 2.1m4.25-2.1 1.65 2.1"
    />
    <path strokeLinecap="round" strokeLinejoin="round" d="M10 12.95v2.05" />
  </svg>
);

const LockIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <rect
      x="4.5"
      y="8.5"
      width="11"
      height="8"
      rx="1.5"
      strokeLinejoin="round"
    />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6.75 8.5V6.75a3.25 3.25 0 0 1 6.5 0V8.5"
    />
  </svg>
);

const MicroscopeIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="m8.25 3.5 2 2m-1.5 4.75 3.75-3.75m-5 3.5 3.75 3.75"
    />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M7.75 7.25 5.5 9.5a3.5 3.5 0 0 0 4.95 4.95l2.25-2.25"
    />
    <path strokeLinecap="round" strokeLinejoin="round" d="M4 16h12" />
  </svg>
);

const ListIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6.5 5.5h8m-8 4.5h8m-8 4.5h8"
    />
    <circle cx="4.25" cy="5.5" r=".75" fill="currentColor" stroke="none" />
    <circle cx="4.25" cy="10" r=".75" fill="currentColor" stroke="none" />
    <circle cx="4.25" cy="14.5" r=".75" fill="currentColor" stroke="none" />
  </svg>
);

const ClapperboardIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M4.5 8.25h11a1 1 0 0 1 1 1v5.25a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 4.5 14.5v-6.25Z"
    />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M4.5 8.25 6.6 4.5m2.9 3.75 2.1-3.75m2.9 3.75 1.4-2.5"
    />
    <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 8.25h12" />
  </svg>
);

const DatabaseIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <ellipse cx="10" cy="5.5" rx="4.75" ry="2.25" />
    <path strokeLinecap="round" strokeLinejoin="round" d="M5.25 5.5v4.5" />
    <path strokeLinecap="round" strokeLinejoin="round" d="M14.75 5.5v4.5" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M5.25 10c0 1.24 2.13 2.25 4.75 2.25s4.75-1.01 4.75-2.25"
    />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M5.25 10v4.5c0 1.24 2.13 2.25 4.75 2.25s4.75-1.01 4.75-2.25V10"
    />
  </svg>
);

const PlugIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M7 4.5v3m6-3v3m-7.25 0h8.5v1.25a4.25 4.25 0 0 1-4.25 4.25v2.5"
    />
    <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 15.5h3.5" />
  </svg>
);

const BarChartIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="currentColor"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <rect x="3" y="12" width="2.5" height="4" rx="0.5" />
    <rect x="7" y="8" width="2.5" height="8" rx="0.5" />
    <rect x="11" y="10" width="2.5" height="6" rx="0.5" />
    <rect x="15" y="5" width="2.5" height="11" rx="0.5" />
  </svg>
);

const UsersIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <circle cx="8" cy="7.25" r="2.25" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M4.75 15.25c.5-1.93 1.95-3.25 3.25-3.25s2.75 1.32 3.25 3.25"
    />
    <circle cx="13.75" cy="8" r="1.75" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M12.5 15.25c.35-1.26 1.2-2.22 2.25-2.6"
    />
  </svg>
);

const HelpIcon: FC = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    className="h-4 w-4"
    aria-hidden="true"
  >
    <circle cx="10" cy="10" r="7" />
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M7.85 7.75a2.35 2.35 0 114.04 1.64c-.48.46-.99.78-1.32 1.18-.26.3-.45.62-.45 1.18"
    />
    <circle cx="10" cy="14.2" r=".7" fill="currentColor" stroke="none" />
  </svg>
);

const HamburgerIcon: FC<{ open: boolean }> = ({ open }) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    className="h-5 w-5"
    aria-hidden="true"
  >
    {open ? (
      <>
        <path strokeLinecap="round" d="M5.5 5.5 14.5 14.5" />
        <path strokeLinecap="round" d="M14.5 5.5 5.5 14.5" />
      </>
    ) : (
      <>
        <path strokeLinecap="round" d="M3.75 5.5h12.5" />
        <path strokeLinecap="round" d="M3.75 10h12.5" />
        <path strokeLinecap="round" d="M3.75 14.5h12.5" />
      </>
    )}
  </svg>
);

const DropdownChevron: FC<{ isActive: boolean }> = ({ isActive }) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 20 20"
    fill="currentColor"
    className={clsx(
      "h-3.5 w-3.5 transition-transform duration-200",
      isActive ? "rotate-180 text-current" : "text-foreground-muted/80",
    )}
    aria-hidden="true"
  >
    <path
      fillRule="evenodd"
      d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.51a.75.75 0 01-1.08 0l-4.25-4.51a.75.75 0 01.02-1.06z"
      clipRule="evenodd"
    />
  </svg>
);

const TopBarIconButton: FC<
  PropsWithChildren<
    {
      ariaLabel: string;
    } & Omit<ComponentPropsWithoutRef<"button">, "aria-label">
  >
> = ({ ariaLabel, className, children, type = "button", ...props }) => (
  <button
    type={type}
    aria-label={ariaLabel}
    title={ariaLabel}
    className={clsx(
      "text-foreground-muted hover:text-foreground border-border-strong bg-background inline-flex h-7 w-7 items-center justify-center rounded-full border transition-colors",
      className,
    )}
    {...props}
  >
    {children}
  </button>
);

const WordmarkLink: FC<{ className?: string }> = ({ className }) => (
  <Link
    href="/observatory"
    className={clsx("flex min-w-0 items-center gap-2 no-underline", className)}
  >
    <img
      src="/Assets/Softmax brand mark.svg"
      alt=""
      aria-hidden="true"
      className="h-6 w-auto shrink-0"
    />
    <img
      src="/Assets/softmax_wordmark.png"
      alt="Softmax"
      className="h-4 w-auto shrink-0 dark:[filter:brightness(0)_invert(1)]"
    />
  </Link>
);

const DesktopMenuLink: FC<
  PropsWithChildren<{
    href: string;
    isActive: boolean;
  }>
> = ({ href, children, isActive }) => (
  <Link
    href={href}
    className={clsx(
      "inline-flex h-full items-center border-b-0 px-2.5 text-sm whitespace-nowrap no-underline transition-colors",
      isActive
        ? "text-[var(--accent-strong)] shadow-[inset_0_-4px_0_var(--accent-strong)]"
        : "text-foreground-muted hover:text-foreground",
    )}
  >
    {children}
  </Link>
);

const DesktopNavDropdown: FC<{
  label: string;
  icon?: ReactNode;
  links: MenuLinkItem[];
  activeItemClassName?: string;
  inactiveItemClassName?: string;
  itemClassName?: string;
}> = ({
  label,
  icon,
  links,
  activeItemClassName,
  inactiveItemClassName,
  itemClassName,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const anyActive = links.some((link) => link.isActive);

  const { refs, floatingStyles, context } = useFloating({
    open: isOpen,
    onOpenChange: setIsOpen,
    placement: "bottom-start",
    middleware: [offset(0), flip()],
  });

  const hover = useHover(context, { handleClose: safePolygon() });
  const { getReferenceProps, getFloatingProps } = useInteractions([hover]);

  return (
    <>
      <button
        type="button"
        ref={refs.setReference}
        {...getReferenceProps()}
        className={clsx(
          "inline-flex h-full appearance-none items-center gap-1.5 border-0 bg-transparent px-2.5 text-sm shadow-none transition-colors outline-none",
          anyActive
            ? "text-[var(--accent-strong)] shadow-[inset_0_-4px_0_var(--accent-strong)]"
            : "text-foreground-muted hover:text-foreground",
        )}
      >
        {icon}
        <span>{label}</span>
        <DropdownChevron isActive={anyActive || isOpen} />
      </button>
      {isOpen && (
        <div
          ref={refs.setFloating}
          style={floatingStyles}
          className="border-border-strong bg-surface z-50 min-w-44 rounded-xl border p-1.5 shadow-xl"
          {...getFloatingProps()}
        >
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={clsx(
                "flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] no-underline transition-colors",
                link.isActive
                  ? (activeItemClassName ??
                      "bg-[var(--accent-soft)] text-[var(--accent-strong)]")
                  : (inactiveItemClassName ??
                      "text-foreground-muted hover:text-foreground hover:bg-surface-alt"),
                itemClassName,
              )}
            >
              {link.icon ? <NavIcon>{link.icon}</NavIcon> : null}
              <span>{link.label}</span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
};

const HelpMenuButton: FC<{
  apiBaseUrl: string;
  isSoftmaxTeamMember: boolean;
}> = ({ apiBaseUrl, isSoftmaxTeamMember }) => (
  <Dropdown
    render={({ close }) => (
      <DropdownMenu>
        <DropdownMenuItem
          title="Public API docs"
          onClick={() => {
            window.open(`${apiBaseUrl}/docs`, "_blank");
            close();
          }}
        />
        {isSoftmaxTeamMember && (
          <DropdownMenuItem
            title="Private API docs"
            onClick={() => {
              window.open("/api/observatory/internal/docs", "_blank");
              close();
            }}
          />
        )}
        <DropdownMenuItem
          title="Get help on Discord"
          onClick={() => {
            window.open(DISCORD_INVITE_URL, "_blank");
            close();
          }}
        />
      </DropdownMenu>
    )}
  >
    <TopBarIconButton ariaLabel="Help">
      <HelpIcon />
    </TopBarIconButton>
  </Dropdown>
);

const UtilityTooltip: FC<PropsWithChildren<{ label: string }>> = ({
  label,
  children,
}) => (
  <Tooltip
    placement="bottom"
    offsetPx={8}
    className="rounded-md px-2 py-1 text-xs shadow-lg"
    render={() => <span className="text-xs whitespace-nowrap">{label}</span>}
  >
    {children}
  </Tooltip>
);

const formatThemeLabel = (theme: string | undefined) =>
  `Theme: ${theme ? theme[0].toUpperCase() + theme.slice(1) : "System"}`;

const ThemeToggleWithTooltip: FC = () => {
  const { theme } = useTheme();

  return (
    <UtilityTooltip label={formatThemeLabel(theme)}>
      <ThemeToggle />
    </UtilityTooltip>
  );
};

const MobileNavSection: FC<{
  section: MenuSection;
  defaultOpen?: boolean;
  onNavigate: () => void;
}> = ({ section, defaultOpen = false, onNavigate }) => {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const hasActiveItem = section.links.some((link) => link.isActive);

  useEffect(() => {
    if (hasActiveItem) setIsOpen(true);
  }, [hasActiveItem]);

  return (
    <section className="border-border-strong/70 min-w-0 border-b pb-1">
      <button
        type="button"
        className="box-border flex w-full min-w-0 items-center gap-3 px-4 py-3 text-left"
        onClick={() => setIsOpen((value) => !value)}
      >
        {section.icon ? <NavIcon>{section.icon}</NavIcon> : null}
        <span className="text-foreground min-w-0 flex-1 text-[15px] font-semibold tracking-[-0.01em]">
          {section.label}
        </span>
        <DropdownChevron isActive={isOpen} />
      </button>
      {isOpen && (
        <div className="border-border-strong/60 min-w-0 border-t px-1 pt-1 pb-2">
          {section.links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              onClick={onNavigate}
              className={clsx(
                "flex min-w-0 items-center gap-3 rounded-lg px-3 py-2 text-[14px] font-medium no-underline transition-colors",
                link.isActive
                  ? "bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                  : "text-foreground-muted hover:text-foreground hover:bg-surface-alt",
              )}
            >
              {link.icon ? <NavIcon>{link.icon}</NavIcon> : null}
              <span className="min-w-0">{link.label}</span>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
};

const MobilePrimaryLinks: FC<{
  links: MenuLinkItem[];
  onNavigate: () => void;
}> = ({ links, onNavigate }) => (
  <section className="border-border-strong/70 min-w-0 border-b pb-1">
    {links.map((link) => (
      <Link
        key={link.href}
        href={link.href}
        onClick={onNavigate}
        className={clsx(
          "flex min-w-0 items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] font-semibold no-underline transition-colors",
          link.isActive
            ? "bg-[var(--accent-soft)] text-[var(--accent-strong)]"
            : "text-foreground hover:bg-surface-alt",
        )}
      >
        {link.icon ? <NavIcon>{link.icon}</NavIcon> : null}
        <span className="min-w-0">{link.label}</span>
      </Link>
    ))}
  </section>
);

const MobileAccountSection: FC<{
  currentUser: string;
  devMode: boolean;
  onNavigate: () => void;
}> = ({ currentUser, devMode, onNavigate }) => {
  const router = useRouter();
  const [isOpen, setIsOpen] = useState(false);
  const { isVisible: debugPanelVisible, toggle: toggleDebugPanel } =
    useDebugPanelVisible();
  const { isActuallySoftmaxTeamMember, actAsExternal, toggleActAsExternal } =
    use(AppContext);

  const itemClassName =
    "text-foreground hover:bg-surface-alt box-border flex w-full min-w-0 appearance-none items-center gap-3 rounded-lg border-0 bg-transparent px-3 py-2.5 text-left text-[15px] font-semibold shadow-none transition-colors";

  return (
    <section className="border-border-strong/70 min-w-0 border-b pb-1">
      <button
        type="button"
        className="box-border flex w-full min-w-0 items-center gap-3 px-4 py-3 text-left"
        onClick={() => setIsOpen((value) => !value)}
      >
        <span className="text-foreground-muted inline-flex h-4 w-4 shrink-0 items-center justify-center">
          <AccountIcon />
        </span>
        <div className="text-foreground min-w-0 flex-1 text-[15px] font-semibold tracking-[-0.01em]">
          Account
        </div>
        <DropdownChevron isActive={isOpen} />
      </button>
      {isOpen && (
        <div className="border-border-strong/60 min-w-0 border-t px-1 pt-1 pb-2">
          <div className="text-foreground px-3 py-2 text-sm leading-tight break-all">
            {currentUser}
          </div>
          {isActuallySoftmaxTeamMember && actAsExternal && (
            <div className="px-3 pb-2 text-xs text-amber-700 dark:text-amber-400">
              Acting as: External
            </div>
          )}
          {isActuallySoftmaxTeamMember && (
            <>
              <button
                type="button"
                className={itemClassName}
                onClick={() => {
                  captureAnalyticsEvent(
                    actAsExternal
                      ? ANALYTICS_EVENTS.observatoryNavbarActAsSoftmaxClicked
                      : ANALYTICS_EVENTS.observatoryNavbarActAsExternalClicked,
                    { source: ANALYTICS_SOURCES.observatoryNavbar },
                  );
                  toggleActAsExternal();
                  onNavigate();
                  router.refresh();
                }}
              >
                {actAsExternal ? "Act as Softmax user" : "Act as external user"}
              </button>
            </>
          )}
          <button
            type="button"
            className={itemClassName}
            onClick={() => {
              toggleDebugPanel();
              onNavigate();
            }}
          >
            {debugPanelVisible
              ? "Hide API requests panel"
              : "Show API requests panel"}
          </button>
          {isActuallySoftmaxTeamMember && !actAsExternal && (
            <button
              type="button"
              className={itemClassName}
              onClick={() => {
                router.push(serviceAccountsRoute());
                onNavigate();
              }}
            >
              Service Accounts
            </button>
          )}
          <button
            type="button"
            className={itemClassName}
            onClick={() => {
              router.push("/account");
              onNavigate();
            }}
          >
            Account Settings
          </button>
          {devMode ? (
            <div className="text-foreground-subtle px-3 py-2 text-xs leading-relaxed">
              Auth is set via DEV_AUTH_TOKEN. Sign out is not available in dev
              mode.
            </div>
          ) : (
            <button
              type="button"
              className={itemClassName}
              onClick={() => {
                onNavigate();
                performTrackedSignOut({
                  event: ANALYTICS_EVENTS.observatoryNavbarSignOutClicked,
                  properties: {
                    source: ANALYTICS_SOURCES.observatoryNavbar,
                  },
                });
              }}
            >
              Sign out
            </button>
          )}
        </div>
      )}
    </section>
  );
};

const DesktopTopNav: FC<{
  currentUser: string;
  devMode: boolean;
  primaryLinks: MenuLinkItem[];
  secondarySections: MenuSection[];
  apiBaseUrl: string;
  isSoftmaxTeamMember: boolean;
}> = ({
  currentUser,
  devMode,
  primaryLinks,
  secondarySections,
  apiBaseUrl,
  isSoftmaxTeamMember,
}) => (
  <div
    className="hidden h-11 items-stretch gap-3 md:flex"
    data-testid="desktop-top-nav"
  >
    <div className="flex shrink-0 items-center">
      <WordmarkLink />
    </div>
    <div
      className="flex min-w-0 flex-1 items-stretch overflow-x-auto overflow-y-hidden [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      data-testid="desktop-nav-links"
    >
      <div className="flex h-full min-w-max items-stretch">
        {primaryLinks.map((link) => (
          <DesktopMenuLink
            key={link.href}
            href={link.href}
            isActive={link.isActive}
          >
            <span className="inline-flex items-center gap-2">
              {link.icon ? <NavIcon>{link.icon}</NavIcon> : null}
              <span>{link.label}</span>
            </span>
          </DesktopMenuLink>
        ))}
        {secondarySections.map((section) => (
          <DesktopNavDropdown
            key={section.label}
            label={section.label}
            icon={section.icon ? <NavIcon>{section.icon}</NavIcon> : undefined}
            links={section.links}
          />
        ))}
      </div>
    </div>
    <div
      className="flex shrink-0 items-center gap-1.5"
      data-testid="desktop-top-nav-controls"
    >
      <AutoRefreshBadge />
      <UtilityTooltip label="Help">
        <HelpMenuButton
          apiBaseUrl={apiBaseUrl}
          isSoftmaxTeamMember={isSoftmaxTeamMember}
        />
      </UtilityTooltip>
      <ThemeToggleWithTooltip />
      <UtilityTooltip label="Account">
        <UserDropdown currentUser={currentUser} devMode={devMode} />
      </UtilityTooltip>
    </div>
  </div>
);

const MobileTopNav: FC<{
  menuOpen: boolean;
  setMenuOpen: (open: boolean) => void;
}> = ({ menuOpen, setMenuOpen }) => (
  <div
    className="box-border flex h-12 w-full items-center justify-between md:hidden"
    data-testid="mobile-top-nav"
  >
    <WordmarkLink />
    <TopBarIconButton
      ariaLabel={menuOpen ? "Close navigation menu" : "Open navigation menu"}
      onClick={() => setMenuOpen(!menuOpen)}
      data-testid="mobile-nav-trigger"
    >
      <HamburgerIcon open={menuOpen} />
    </TopBarIconButton>
  </div>
);

const MobileNavOverlay: FC<{
  open: boolean;
  close: () => void;
  currentUser: string;
  devMode: boolean;
  primaryLinks: MenuLinkItem[];
  secondarySections: MenuSection[];
  apiBaseUrl: string;
  isSoftmaxTeamMember: boolean;
}> = ({
  open,
  close,
  currentUser,
  devMode,
  primaryLinks,
  secondarySections,
  apiBaseUrl,
  isSoftmaxTeamMember,
}) => {
  useEffect(() => {
    if (!open) return;

    const previousBodyOverflow = document.body.style.overflow;
    const previousHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = "hidden";
    document.documentElement.style.overflow = "hidden";

    return () => {
      document.body.style.overflow = previousBodyOverflow;
      document.documentElement.style.overflow = previousHtmlOverflow;
    };
  }, [open]);

  if (!open) return null;

  return (
    <div
      className="bg-background fixed inset-0 z-50 box-border flex h-dvh w-screen max-w-none flex-col overflow-hidden md:hidden"
      data-testid="mobile-nav-overlay"
    >
      <div className="border-border-strong bg-background box-border flex h-12 w-full shrink-0 items-center justify-between border-b px-4">
        <WordmarkLink />
        <TopBarIconButton ariaLabel="Close navigation menu" onClick={close}>
          <HamburgerIcon open />
        </TopBarIconButton>
      </div>
      <div className="box-border min-h-0 w-full flex-1 overflow-x-hidden overflow-y-auto">
        <div className="mx-auto box-border flex w-full max-w-md min-w-0 flex-col px-4 py-4">
          <MobilePrimaryLinks links={primaryLinks} onNavigate={close} />
          {secondarySections.map((section, index) => (
            <MobileNavSection
              key={section.label}
              section={section}
              defaultOpen={index === 0}
              onNavigate={close}
            />
          ))}
          <MobileAccountSection
            currentUser={currentUser}
            devMode={devMode}
            onNavigate={close}
          />
          <div className="border-border-strong/70 flex min-w-0 items-center justify-between gap-3 px-4 py-3">
            <div className="min-w-0 shrink overflow-hidden">
              <AutoRefreshBadge />
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <HelpMenuButton
                apiBaseUrl={apiBaseUrl}
                isSoftmaxTeamMember={isSoftmaxTeamMember}
              />
              <ThemeToggle />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export const TopMenu: FC<{ currentUser: string; devMode: boolean }> = ({
  currentUser,
  devMode,
}) => {
  const pathname = usePathname();
  const { apiBaseUrl, isSoftmaxAdmin, isSoftmaxTeamMember } = use(AppContext);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  const sections = useMemo(() => {
    const isPolicyFlowActive =
      pathname.startsWith("/observatory/my-policies") ||
      pathname.startsWith("/observatory/policies/");
    const isUniverseActive = pathname.startsWith("/observatory/universe");
    const isHomeActive = pathname.startsWith("/observatory/home");
    const isLeaderboardActive = pathname.startsWith("/observatory/leaderboard");
    const isMyPoliciesActive = isPolicyFlowActive;
    const isPoliciesActive =
      pathname === "/" || pathname === "/observatory/all-policies";
    const isFreeplayActive = pathname.startsWith("/observatory/freeplay");
    const isTournamentActive = pathname.startsWith("/observatory/tournament");

    const primaryLinks: MenuLinkItem[] = [
      {
        href: homeRoute(),
        isActive: isHomeActive,
        label: "Home",
        icon: <HomeIcon />,
      },
      {
        href: tournamentRoute({ mode: "freeplay" }),
        isActive: isFreeplayActive,
        label: "Freeplay",
        icon: <SoccerBallIcon />,
      },
      {
        href: tournamentRoute({ mode: "tournament" }),
        isActive: isTournamentActive,
        label: "Tournament",
        icon: <TrophyIcon />,
      },
      {
        href: myPoliciesRoute(),
        isActive: isMyPoliciesActive,
        label: "My Policies",
        icon: <ListIcon />,
      },
    ];

    const builtSections: MenuSection[] = [
      {
        label: "Main",
        icon: <HomeIcon />,
        links: primaryLinks,
      },
    ];

    if (isSoftmaxTeamMember) {
      const adminLinks: MenuLinkItem[] = [
        {
          href: policiesRoute(),
          isActive: isPoliciesActive,
          label: "All Policies",
          icon: <ListIcon />,
        },
        {
          href: episodeJobsRoute(),
          isActive: pathname.startsWith("/observatory/episode-job"),
          label: "Episode Jobs",
          icon: <ClapperboardIcon />,
        },
        {
          href: sqlQueryRoute(),
          isActive: pathname === "/observatory/sql-query",
          label: "SQL Query",
          icon: <DatabaseIcon />,
        },
        {
          href: smartPlugsRoute(),
          isActive: pathname.startsWith("/observatory/infra/smart-plugs"),
          label: "Smart Plugs",
          icon: <PlugIcon />,
        },
        {
          href: bedrockUsageRoute(),
          isActive: pathname.startsWith("/observatory/admin/bedrock-usage"),
          label: "Bedrock Usage",
          icon: <BarChartIcon />,
        },
      ];

      if (isSoftmaxAdmin) {
        adminLinks.push({
          href: adminUsersRoute(),
          isActive: pathname.startsWith("/observatory/admin"),
          label: "Users",
          icon: <UsersIcon />,
        });
      }

      builtSections.push({
        label: "Admin",
        icon: <LockIcon />,
        links: adminLinks,
      });

      builtSections.push({
        label: "Experimental",
        icon: <MicroscopeIcon />,
        links: [
          {
            href: bardoRoute(),
            isActive: pathname.startsWith("/observatory/bardo"),
            label: "Bardo",
          },
          {
            href: chatpropRoute(),
            isActive: pathname.startsWith("/observatory/chatprop"),
            label: "Chatprop",
          },
          {
            href: diagnoseRoute(),
            isActive: pathname.startsWith("/observatory/diagnose"),
            label: "Diagnose",
          },
          {
            href: leaderboardRoute(),
            isActive: isLeaderboardActive,
            label: "Leaderboard",
          },
          {
            href: pantheonRoute(),
            isActive: pathname.startsWith("/observatory/pantheon"),
            label: "Pantheon",
          },
          {
            href: profileRoute(),
            isActive: pathname.startsWith("/observatory/profile"),
            label: "Profile",
          },
          {
            href: trainBoardRoute(),
            isActive: pathname.startsWith("/observatory/train-board"),
            label: "Train Board",
          },
          {
            href: universeRoute(),
            isActive: isUniverseActive,
            label: "Universe",
          },
        ],
      });
    }

    return builtSections;
  }, [isSoftmaxAdmin, isSoftmaxTeamMember, pathname]);

  const [primarySection, ...secondarySections] = sections;

  return (
    <nav
      className="border-border-strong bg-surface border-b px-4 md:px-6"
      data-testid="top-menu-shell"
    >
      <DesktopTopNav
        currentUser={currentUser}
        devMode={devMode}
        primaryLinks={primarySection.links}
        secondarySections={secondarySections}
        apiBaseUrl={apiBaseUrl}
        isSoftmaxTeamMember={isSoftmaxTeamMember}
      />
      <MobileTopNav menuOpen={mobileMenuOpen} setMenuOpen={setMobileMenuOpen} />
      <MobileNavOverlay
        open={mobileMenuOpen}
        close={() => setMobileMenuOpen(false)}
        currentUser={currentUser}
        devMode={devMode}
        primaryLinks={primarySection.links}
        secondarySections={secondarySections}
        apiBaseUrl={apiBaseUrl}
        isSoftmaxTeamMember={isSoftmaxTeamMember}
      />
      <div
        className="-mx-4 h-px bg-[var(--accent)]/70 md:-mx-6"
        aria-hidden="true"
      />
    </nav>
  );
};
