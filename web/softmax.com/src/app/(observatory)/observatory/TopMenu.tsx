"use client";
import clsx from "clsx";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import {
  flip,
  offset,
  safePolygon,
  useFloating,
  useHover,
  useInteractions,
} from "@floating-ui/react";
import {
  CSSProperties,
  FC,
  PropsWithChildren,
  use,
  useEffect,
  useState,
} from "react";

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
  policyDashboardRoute,
  trainBoardRoute,
  smartPlugsRoute,
  sqlQueryRoute,
  tournamentRoute,
} from "@observatory/lib/routes";
import {
  seasonNameFromRef,
  seasonTabModeForTournamentType,
  type SeasonTabMode,
} from "@observatory/lib/tournament/tabMode";

import { AppContext } from "./AppContext";
import { UserDropdown } from "./UserDropdown";

const MenuLink: FC<
  PropsWithChildren<{
    href: string;
    isActive: boolean;
    className?: string;
    activeClassName?: string;
    inactiveClassName?: string;
    style?: CSSProperties;
  }>
> = ({
  href,
  children,
  isActive = false,
  className,
  activeClassName,
  inactiveClassName,
  style,
}) => {
  return (
    <Link
      href={href}
      style={style}
      className={clsx(
        "hover:bg-surface-alt border-b-2 px-5 py-4 no-underline transition-all duration-200",
        isActive
          ? (activeClassName ?? "border-blue-500 text-blue-500")
          : (inactiveClassName ??
              "text-foreground-muted hover:text-foreground border-transparent"),
        className,
      )}
    >
      {children}
    </Link>
  );
};

const ExperimentalDropdown: FC<{
  links: { href: string; isActive: boolean; label: string }[];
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
  const searchParams = useSearchParams();
  const {
    apiBaseUrl,
    isSoftmaxAdmin,
    isActuallySoftmaxAdmin,
    isSoftmaxTeamMember,
    isActuallySoftmaxTeamMember,
    actAsExternal,
    repo,
  } = use(AppContext);

  const isPoliciesActive =
    pathname === "/" || pathname.startsWith("/observatory/policies");
  const isTournamentRoute = pathname.startsWith("/observatory/tournament");
  const modeParam = searchParams.get("mode");
  const [inferredMode, setInferredMode] = useState<SeasonTabMode | null>(null);

  useEffect(() => {
    let cancelled = false;

    if (modeParam === "freeplay" || modeParam === "tournament") {
      setInferredMode(modeParam);
      return () => {
        cancelled = true;
      };
    }

    if (!pathname.startsWith("/observatory/tournament/")) {
      setInferredMode(null);
      return () => {
        cancelled = true;
      };
    }

    const seasonSegment = pathname.split("/")[3];
    if (!seasonSegment) {
      setInferredMode(null);
      return () => {
        cancelled = true;
      };
    }

    let decoded = seasonSegment;
    try {
      decoded = decodeURIComponent(seasonSegment);
    } catch {
      decoded = seasonSegment;
    }
    const seasonName = seasonNameFromRef(decoded);

    repo
      .getSeason(seasonName)
      .then((season) => {
        if (!cancelled) {
          setInferredMode(
            seasonTabModeForTournamentType(season.tournament_type),
          );
        }
      })
      .catch(() => {
        if (!cancelled) {
          setInferredMode("freeplay");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [modeParam, pathname, repo]);

  const effectiveMode: SeasonTabMode =
    modeParam === "freeplay" || modeParam === "tournament"
      ? modeParam
      : (inferredMode ?? "freeplay");
  const isFreeplayActive = isTournamentRoute && effectiveMode === "freeplay";
  const isTournamentActive =
    isTournamentRoute && effectiveMode === "tournament";
  const vibeservatoryMenuLinks = [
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
      href: policyDashboardRoute(),
      isActive: pathname.startsWith("/observatory/policy-dashboard"),
      label: "Dashboard",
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
  ];

  return (
    <nav className="border-border-strong bg-surface flex items-start border-b px-6">
      <Link
        href="/observatory"
        className="flex shrink-0 items-center gap-2 py-4 pr-6 no-underline"
      >
        <img
          src="/Assets/Softmax brand mark.svg"
          alt=""
          aria-hidden="true"
          className="h-6 w-auto"
        />
        <span className="text-foreground text-sm font-semibold">
          Observatory
        </span>
      </Link>
      <div className="flex min-w-0 flex-1">
        <MenuLink href={policiesRoute()} isActive={isPoliciesActive}>
          Policies
        </MenuLink>
        <MenuLink
          href={tournamentRoute({ mode: "freeplay" })}
          isActive={isFreeplayActive}
        >
          Freeplay
        </MenuLink>
        <MenuLink
          href={tournamentRoute({ mode: "tournament" })}
          isActive={isTournamentActive}
        >
          Tournament
        </MenuLink>
        {isSoftmaxTeamMember && (
          <>
            <MenuLink
              href={episodeJobsRoute()}
              isActive={pathname.startsWith("/observatory/episode-job")}
            >
              Episode Jobs
            </MenuLink>
            <MenuLink
              href={sqlQueryRoute()}
              isActive={pathname === "/observatory/sql-query"}
            >
              SQL Query
            </MenuLink>
            <MenuLink
              href={smartPlugsRoute()}
              isActive={pathname.startsWith("/observatory/infra/smart-plugs")}
            >
              Smart Plugs
            </MenuLink>
            {isSoftmaxAdmin && (
              <MenuLink
                href={adminUsersRoute()}
                isActive={pathname.startsWith("/observatory/admin")}
              >
                Admin
              </MenuLink>
            )}
            <ExperimentalDropdown links={vibeservatoryMenuLinks} />
          </>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-3 pt-3">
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
        <div className="flex flex-col items-end">
          <UserDropdown currentUser={currentUser} devMode={devMode} />
          {isActuallySoftmaxTeamMember && (
            <span
              className={clsx(
                "text-[10px] font-medium",
                actAsExternal
                  ? "text-yellow-600 dark:text-yellow-400"
                  : isActuallySoftmaxAdmin
                    ? "text-blue-600 dark:text-blue-400"
                    : "text-foreground-muted",
              )}
            >
              {actAsExternal
                ? "External"
                : isActuallySoftmaxAdmin
                  ? "Admin"
                  : "Softmax"}
            </span>
          )}
        </div>
        <ThemeToggle />
      </div>
    </nav>
  );
};
