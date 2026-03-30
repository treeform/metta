"use client";
import clsx from "clsx";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  flip,
  offset,
  safePolygon,
  useFloating,
  useHover,
  useInteractions,
} from "@floating-ui/react";
import { FC, PropsWithChildren, use, useState } from "react";

import { AutoRefreshBadge } from "@observatory/components/AutoRefreshBadge";
import {
  Dropdown,
  DropdownMenu,
  DropdownMenuItem,
} from "@observatory/components/Dropdown";
import { ThemeToggle } from "@observatory/components/ThemeToggle";
import {
  adminUsersRoute,
  bardoRoute,
  chatpropRoute,
  diagnoseRoute,
  episodeJobsRoute,
  pantheonRoute,
  policiesRoute,
  profileRoute,
  trainBoardRoute,
  smartPlugsRoute,
  sqlQueryRoute,
  tournamentRoute,
  universeRoute,
} from "@observatory/lib/routes";

import { AppContext } from "./AppContext";
import { UserDropdown } from "./UserDropdown";

const MenuLink: FC<
  PropsWithChildren<{
    href: string;
    isActive: boolean;
    className?: string;
  }>
> = ({ href, children, isActive, className }) => {
  return (
    <Link
      href={href}
      className={clsx(
        "hover:bg-surface-alt border-b-2 px-4 py-3 whitespace-nowrap no-underline transition-all duration-200 md:px-5 md:py-4",
        isActive
          ? "border-blue-500 text-blue-500"
          : "text-foreground-muted hover:text-foreground border-transparent",
        className,
      )}
    >
      {children}
    </Link>
  );
};

type MenuLinkItem = {
  href: string;
  isActive: boolean;
  label: string;
};

const ExperimentalDropdown: FC<{
  links: MenuLinkItem[];
}> = ({ links }) => {
  const [isOpen, setIsOpen] = useState(false);
  const anyActive = links.some((l) => l.isActive);

  const { refs, floatingStyles, context } = useFloating({
    open: isOpen,
    onOpenChange: setIsOpen,
    placement: "bottom-start",
    middleware: [offset(0), flip()],
  });

  const hover = useHover(context, {
    handleClose: safePolygon(),
  });
  const { getReferenceProps, getFloatingProps } = useInteractions([hover]);

  return (
    <>
      <div
        ref={refs.setReference}
        {...getReferenceProps()}
        className={clsx(
          "cursor-default border-b-2 px-5 py-4 transition-all duration-200",
          anyActive
            ? "border-blue-500 text-blue-500"
            : "text-foreground-muted hover:text-foreground border-transparent",
        )}
      >
        Experimental
      </div>
      {isOpen && (
        <div
          ref={refs.setFloating}
          style={floatingStyles}
          className="border-border-strong bg-surface z-50 rounded-md border py-1 shadow-xl"
          {...getFloatingProps()}
        >
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={clsx(
                "block px-4 py-2 text-sm tracking-wide italic no-underline transition-colors",
                link.isActive
                  ? "text-violet-500"
                  : "text-violet-400 hover:text-violet-600",
              )}
              style={{ fontFamily: "'Comic Sans MS', 'Marker Felt', cursive" }}
            >
              {link.label}
            </Link>
          ))}
        </div>
      )}
    </>
  );
};

export const TopMenu: FC<{ currentUser: string; devMode: boolean }> = ({
  currentUser,
  devMode,
}) => {
  const pathname = usePathname();
  const {
    apiBaseUrl,
    isSoftmaxAdmin,
    isActuallySoftmaxAdmin,
    isSoftmaxTeamMember,
    isActuallySoftmaxTeamMember,
    actAsExternal,
  } = use(AppContext);

  const isPoliciesActive =
    pathname === "/" || pathname.startsWith("/observatory/policies");
  const isUniverseActive = pathname.startsWith("/observatory/universe");
  const isFreeplayActive = pathname.startsWith("/observatory/freeplay");
  const isTournamentActive = pathname.startsWith("/observatory/tournament");
  const primaryLinks: MenuLinkItem[] = [
    {
      href: policiesRoute(),
      isActive: isPoliciesActive,
      label: "Policies",
    },
    {
      href: tournamentRoute({ mode: "freeplay" }),
      isActive: isFreeplayActive,
      label: "Freeplay",
    },
    {
      href: tournamentRoute({ mode: "tournament" }),
      isActive: isTournamentActive,
      label: "Tournament",
    },
  ];

  if (isSoftmaxTeamMember) {
    primaryLinks.unshift({
      href: universeRoute(),
      isActive: isUniverseActive,
      label: "Universe",
    });
    primaryLinks.push(
      {
        href: episodeJobsRoute(),
        isActive: pathname.startsWith("/observatory/episode-job"),
        label: "Episode Jobs",
      },
      {
        href: sqlQueryRoute(),
        isActive: pathname === "/observatory/sql-query",
        label: "SQL Query",
      },
    );
  }

  if (isSoftmaxAdmin) {
    primaryLinks.push({
      href: adminUsersRoute(),
      isActive: pathname.startsWith("/observatory/admin"),
      label: "Admin",
    });
  }

  const vibeservatoryMenuLinks: MenuLinkItem[] = [
    {
      href: bardoRoute(),
      isActive: pathname.startsWith("/observatory/bardo"),
      label: "Bardo",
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
      href: diagnoseRoute(),
      isActive: pathname.startsWith("/observatory/diagnose"),
      label: "Diagnose",
    },
    {
      href: trainBoardRoute(),
      isActive: pathname.startsWith("/observatory/train-board"),
      label: "Train Board",
    },
    {
      href: chatpropRoute(),
      isActive: pathname.startsWith("/observatory/chatprop"),
      label: "Chatprop",
    },
    {
      href: smartPlugsRoute(),
      isActive: pathname.startsWith("/observatory/infra/smart-plugs"),
      label: "Smart Plugs",
    },
  ];
  const roleLabel = actAsExternal
    ? "External"
    : isActuallySoftmaxAdmin
      ? "Admin"
      : "Softmax";
  const roleClassName = clsx(
    "text-[10px] font-medium",
    actAsExternal
      ? "text-yellow-600 dark:text-yellow-400"
      : isActuallySoftmaxAdmin
        ? "text-blue-600 dark:text-blue-400"
        : "text-foreground-muted",
  );

  return (
    <nav
      className="border-border-strong bg-surface flex flex-wrap items-start gap-x-4 gap-y-2 border-b px-4 py-3 md:flex-nowrap md:items-center md:gap-y-0 md:px-6 md:py-0"
      data-testid="top-menu-shell"
    >
      <Link
        href="/observatory"
        className="order-1 flex min-w-0 shrink items-center gap-2 overflow-hidden no-underline md:py-4 md:pr-6"
      >
        <img
          src="/Assets/Softmax brand mark.svg"
          alt=""
          aria-hidden="true"
          className="h-6 w-auto shrink-0"
        />
        <span className="text-foreground min-w-0 truncate text-sm font-semibold">
          Observatory
        </span>
      </Link>
      <div
        className="order-2 ml-auto flex min-w-0 flex-wrap items-center justify-end gap-2 sm:gap-3 md:order-3 md:flex-none md:shrink-0"
        data-testid="top-menu-controls"
      >
        <AutoRefreshBadge />
        <Dropdown
          render={({ close }) => (
            <DropdownMenu>
              <DropdownMenuItem
                title="Public API"
                onClick={() => {
                  window.open(`${apiBaseUrl}/docs`, "_blank");
                  close();
                }}
              />
              {isSoftmaxTeamMember && (
                <DropdownMenuItem
                  title="Internal API"
                  onClick={() => {
                    window.open("/api/observatory/internal/docs", "_blank");
                    close();
                  }}
                />
              )}
            </DropdownMenu>
          )}
        >
          <span className="text-foreground-muted hover:text-foreground border-border-strong cursor-pointer rounded border px-2 py-1 text-sm whitespace-nowrap transition-colors">
            API Docs
          </span>
        </Dropdown>
        <div className="flex max-w-[12rem] min-w-0 flex-col items-end">
          <UserDropdown currentUser={currentUser} devMode={devMode} />
          {isActuallySoftmaxTeamMember && (
            <span className={roleClassName}>{roleLabel}</span>
          )}
        </div>
        <ThemeToggle />
      </div>
      <div
        className="border-border-strong order-3 -mx-4 basis-full overflow-x-auto overflow-y-hidden border-t md:order-2 md:mx-0 md:min-w-0 md:flex-1 md:basis-auto md:border-t-0"
        data-testid="top-menu-links-scroll"
      >
        <div className="flex min-w-max items-stretch px-2 md:min-w-0 md:px-0">
          {primaryLinks.map((link) => (
            <MenuLink key={link.href} href={link.href} isActive={link.isActive}>
              {link.label}
            </MenuLink>
          ))}
          {isSoftmaxTeamMember && (
            <>
              <div
                className="hidden md:flex"
                data-testid="experimental-dropdown-desktop"
              >
                <ExperimentalDropdown links={vibeservatoryMenuLinks} />
              </div>
              {vibeservatoryMenuLinks.map((link) => (
                <MenuLink
                  key={link.href}
                  href={link.href}
                  isActive={link.isActive}
                  className="md:hidden"
                >
                  {link.label}
                </MenuLink>
              ))}
            </>
          )}
        </div>
      </div>
    </nav>
  );
};
