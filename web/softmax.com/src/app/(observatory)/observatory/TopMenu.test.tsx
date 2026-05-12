// @vitest-environment jsdom

import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import {
  PropsWithChildren,
  ReactElement,
  ReactNode,
  cloneElement,
  isValidElement,
  useState,
} from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DISCORD_INVITE_URL } from "@/lib/constants";
import { AppContext } from "./AppContext";
import { TopMenu } from "./TopMenu";

const {
  usePathnameMock,
  pushMock,
  refreshMock,
  toggleDebugPanelMock,
  openMock,
} = vi.hoisted(() => ({
  usePathnameMock: vi.fn(),
  pushMock: vi.fn(),
  refreshMock: vi.fn(),
  toggleDebugPanelMock: vi.fn(),
  openMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  usePathname: usePathnameMock,
  useRouter: () => ({
    push: pushMock,
    refresh: refreshMock,
  }),
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...props
  }: PropsWithChildren<{ href: string }>) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next-auth/react", () => ({
  signOut: vi.fn(),
}));

vi.mock("@floating-ui/react", () => ({
  flip: () => ({}),
  offset: () => ({}),
  safePolygon: () => () => false,
  useFloating: () => ({
    refs: {
      setReference: () => {},
      setFloating: () => {},
    },
    floatingStyles: {},
    context: {},
  }),
  useHover: () => ({}),
  useInteractions: () => ({
    getReferenceProps: () => ({}),
    getFloatingProps: () => ({}),
  }),
  useRole: () => ({}),
  useId: () => "test-tooltip-id",
  useDismiss: () => ({}),
}));

vi.mock("@observatory/lib/debug/useDebugPanelVisible", () => ({
  useDebugPanelVisible: () => ({
    isVisible: false,
    toggle: toggleDebugPanelMock,
  }),
}));

vi.mock("@observatory/components/ThemeToggle", () => ({
  ThemeToggle: () => <span data-testid="theme-toggle">Theme</span>,
}));

vi.mock("@observatory/components/Dropdown", () => ({
  Dropdown: ({
    children,
    render,
  }: PropsWithChildren<{
    render(options: { close(): void }): ReactNode;
  }>) => {
    const [isOpen, setIsOpen] = useState(false);
    const trigger = isValidElement<{ onClick?: () => void }>(children)
      ? cloneElement(children as ReactElement<{ onClick?: () => void }>, {
          onClick: () => {
            const originalOnClick = children.props.onClick as
              | (() => void)
              | undefined;
            originalOnClick?.();
            setIsOpen((value) => !value);
          },
        })
      : children;

    return (
      <div>
        {trigger}
        {isOpen ? render({ close: () => setIsOpen(false) }) : null}
      </div>
    );
  },
  DropdownMenu: ({ children }: PropsWithChildren) => <div>{children}</div>,
  DropdownMenuItem: ({
    title,
    onClick,
  }: {
    title: string;
    onClick: () => void;
  }) => <button onClick={onClick}>{title}</button>,
}));

function renderTopMenu({
  pathname = "/observatory/all-policies",
  isSoftmaxTeamMember = true,
  isSoftmaxAdmin = true,
  isActuallySoftmaxTeamMember = isSoftmaxTeamMember,
  actAsExternal = false,
}: {
  pathname?: string;
  isSoftmaxTeamMember?: boolean;
  isSoftmaxAdmin?: boolean;
  isActuallySoftmaxTeamMember?: boolean;
  actAsExternal?: boolean;
} = {}) {
  usePathnameMock.mockReturnValue(pathname);

  return render(
    <AppContext.Provider
      value={{
        repo: {} as never,
        apiBaseUrl: "https://api.example.com",
        userName: "Test User",
        isSoftmaxTeamMember,
        isActuallySoftmaxTeamMember,
        isSoftmaxAdmin,
        isActuallySoftmaxAdmin: isSoftmaxAdmin,
        actAsExternal,
        toggleActAsExternal: vi.fn(),
      }}
    >
      <TopMenu
        currentUser="averylongemailaddress@example.softmax.com"
        devMode={false}
      />
    </AppContext.Provider>,
  );
}

describe("TopMenu", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("open", openMock);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("splits desktop and mobile navigation into distinct layouts", () => {
    renderTopMenu();

    expect(screen.getByTestId("top-menu-shell").className).toContain(
      "bg-background",
    );
    expect(screen.getByTestId("desktop-top-nav").className).toContain("hidden");
    expect(screen.getByTestId("desktop-nav-links").className).toContain(
      "overflow-x-auto",
    );
    expect(screen.getByTestId("desktop-nav-links").className).toContain(
      "overflow-y-hidden",
    );
    expect(screen.getByTestId("desktop-top-nav-controls")).toBeTruthy();
    expect(screen.getByTestId("mobile-top-nav").className).toContain(
      "md:hidden",
    );
    const wordmarkLinks = screen.getAllByRole("link", { name: "Softmax" });
    expect(wordmarkLinks).toHaveLength(2);
    expect(wordmarkLinks[0].getAttribute("href")).toBe("/observatory");
    expect(wordmarkLinks[1].getAttribute("href")).toBe("/observatory");
    expect(
      screen.getByRole("button", { name: "Open navigation menu" }),
    ).toBeTruthy();
    expect(screen.queryByTestId("mobile-nav-overlay")).toBeNull();
  });

  it("keeps public navigation and hides team-only sections for external users", () => {
    renderTopMenu({
      isSoftmaxTeamMember: false,
      isSoftmaxAdmin: false,
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Open navigation menu" }),
    );

    expect(screen.queryByText("Admin")).toBeNull();
    expect(screen.queryByText("Experimental")).toBeNull();
    expect(screen.queryByText("Universe")).toBeNull();
    expect(screen.queryByText("V2")).toBeNull();
    expect(screen.queryByText("Bardo")).toBeNull();
    expect(screen.queryByText("Freeplay")).toBeNull();
    expect(
      screen
        .getAllByRole("link", { name: "Game of the week" })
        .every(
          (link) =>
            link.getAttribute("href") ===
            "/observatory/v2#tab=leagues&game_of_week=1",
        ),
    ).toBe(true);
  });

  it("opens a help menu with public docs, private docs for team members, and Discord help", () => {
    renderTopMenu();

    const helpButton = screen.getByRole("button", { name: "Help" });

    fireEvent.click(helpButton);
    fireEvent.click(screen.getByText("Public API docs"));
    expect(openMock).toHaveBeenCalledWith(
      "https://api.example.com/docs",
      "_blank",
    );

    fireEvent.click(helpButton);
    fireEvent.click(screen.getByText("Private API docs"));
    expect(openMock).toHaveBeenCalledWith(
      "/api/observatory/internal/docs",
      "_blank",
    );

    fireEvent.click(helpButton);
    fireEvent.click(screen.getByText("Get help on Discord"));
    expect(openMock).toHaveBeenCalledWith(DISCORD_INVITE_URL, "_blank");
  });

  it("hides private docs from external users while keeping public docs and Discord help", () => {
    renderTopMenu({
      isSoftmaxTeamMember: false,
      isSoftmaxAdmin: false,
    });

    fireEvent.click(screen.getByRole("button", { name: "Help" }));

    expect(screen.getByText("Public API docs")).toBeTruthy();
    expect(screen.queryByText("Private API docs")).toBeNull();
    expect(screen.getByText("Get help on Discord")).toBeTruthy();
  });

  it("shows the game of the week menu entry for team members", () => {
    renderTopMenu();

    fireEvent.click(
      screen.getByRole("button", { name: "Open navigation menu" }),
    );

    const v2Links = screen.getAllByText("Game of the week");
    expect(v2Links.length).toBeGreaterThan(0);
    expect(
      screen
        .getAllByRole("link", { name: "Game of the week" })[0]
        .getAttribute("href"),
    ).toBe("/observatory/v2#tab=leagues&game_of_week=1");
  });

  it("lets the v2 shell own navigation on v2 routes", () => {
    renderTopMenu({ pathname: "/observatory/v2" });

    expect(screen.queryByTestId("top-menu-shell")).toBeNull();
  });

  it("uses an account icon trigger and shows the current email in the menu", () => {
    renderTopMenu();

    expect(screen.getByRole("button", { name: "Account" })).toBeTruthy();
    expect(
      screen.queryByText("averylongemailaddress@example.softmax.com"),
    ).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Account" }));

    expect(
      screen.getByText("averylongemailaddress@example.softmax.com"),
    ).toBeTruthy();
    expect(screen.queryByText("Acting as: External")).toBeNull();
  });

  it("shows acting-as state only for internal users impersonating external", () => {
    renderTopMenu({
      isSoftmaxTeamMember: false,
      isSoftmaxAdmin: false,
      isActuallySoftmaxTeamMember: true,
      actAsExternal: true,
    });

    fireEvent.click(screen.getByRole("button", { name: "Account" }));

    expect(screen.getByText("Acting as: External")).toBeTruthy();
  });

  it("routes the account menu credentials entry to the unified page", () => {
    renderTopMenu();

    fireEvent.click(screen.getByRole("button", { name: "Account" }));
    fireEvent.click(screen.getByRole("button", { name: "Credentials" }));

    expect(pushMock).toHaveBeenCalledWith("/observatory/credentials");
    expect(screen.queryByText("Players")).toBeNull();
    expect(screen.queryByText("Service Accounts")).toBeNull();
  });

  it("treats policy detail flows as part of my policies", () => {
    renderTopMenu({
      pathname: "/observatory/policies/versions/pv_123",
    });

    expect(
      screen.getByRole("link", { name: /My Policies/i }).className,
    ).toContain("text-accent-strong");
    expect(screen.getByText("Admin").className).not.toContain(
      "text-accent-strong",
    );
  });

  it("opens a fullscreen mobile menu with expandable sections", () => {
    renderTopMenu();

    fireEvent.click(
      screen.getByRole("button", { name: "Open navigation menu" }),
    );

    const overlay = screen.getByTestId("mobile-nav-overlay");

    expect(overlay).toBeTruthy();
    expect(
      within(overlay).getByRole("button", { name: "Close navigation menu" }),
    ).toBeTruthy();
    expect(within(overlay).getByText("Game of the week")).toBeTruthy();
    expect(within(overlay).getByText("SQL Query")).toBeTruthy();
    expect(within(overlay).getByText("All Policies")).toBeTruthy();
    expect(within(overlay).getByText("Account")).toBeTruthy();

    fireEvent.click(
      within(overlay).getByRole("button", { name: "Experimental" }),
    );
    expect(within(overlay).getByText("Universe")).toBeTruthy();
    expect(within(overlay).getByText("Bardo")).toBeTruthy();
    expect(within(overlay).getByText("Leaderboard")).toBeTruthy();

    fireEvent.click(within(overlay).getByRole("button", { name: /Account/ }));
    expect(
      within(overlay).getAllByText("averylongemailaddress@example.softmax.com")
        .length,
    ).toBeGreaterThan(0);
    expect(
      within(overlay).getByRole("button", { name: "Credentials" }),
    ).toBeTruthy();
    expect(
      within(overlay).getByRole("button", { name: "Account Settings" }),
    ).toBeTruthy();
  });
});
