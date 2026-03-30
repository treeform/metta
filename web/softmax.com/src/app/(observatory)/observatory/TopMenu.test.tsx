// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { PropsWithChildren } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppContext } from "./AppContext";
import { TopMenu } from "./TopMenu";

const { usePathnameMock, pushMock, refreshMock, toggleDebugPanelMock } =
  vi.hoisted(() => ({
    usePathnameMock: vi.fn(),
    pushMock: vi.fn(),
    refreshMock: vi.fn(),
    toggleDebugPanelMock: vi.fn(),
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

vi.mock("@observatory/lib/debug/useDebugPanelVisible", () => ({
  useDebugPanelVisible: () => ({
    isVisible: false,
    toggle: toggleDebugPanelMock,
  }),
}));

vi.mock("@observatory/components/AutoRefreshBadge", () => ({
  AutoRefreshBadge: () => <span data-testid="auto-refresh-badge">Auto</span>,
}));

vi.mock("@observatory/components/ThemeToggle", () => ({
  ThemeToggle: () => <span data-testid="theme-toggle">Theme</span>,
}));

vi.mock("@floating-ui/react", () => ({
  FloatingPortal: ({ children }: PropsWithChildren) => <>{children}</>,
  flip: () => ({}),
  offset: () => ({}),
  safePolygon: () => () => false,
  useClick: () => ({}),
  useDismiss: () => ({}),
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
}));

function renderTopMenu({
  pathname = "/observatory/policies",
  isSoftmaxTeamMember = true,
  isSoftmaxAdmin = true,
}: {
  pathname?: string;
  isSoftmaxTeamMember?: boolean;
  isSoftmaxAdmin?: boolean;
} = {}) {
  usePathnameMock.mockReturnValue(pathname);

  return render(
    <AppContext.Provider
      value={{
        repo: {} as never,
        apiBaseUrl: "https://api.example.com",
        isSoftmaxTeamMember,
        isActuallySoftmaxTeamMember: isSoftmaxTeamMember,
        isSoftmaxAdmin,
        isActuallySoftmaxAdmin: isSoftmaxAdmin,
        actAsExternal: false,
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
  });

  afterEach(() => {
    cleanup();
  });

  it("keeps mobile controls separate from a swipeable tab strip", () => {
    renderTopMenu();

    expect(screen.getByTestId("top-menu-shell").className).toContain(
      "flex-wrap",
    );
    expect(screen.getByTestId("top-menu-shell").className).toContain(
      "items-start",
    );
    expect(screen.getByTestId("top-menu-controls").className).toContain(
      "flex-wrap",
    );
    expect(screen.getByTestId("top-menu-links-scroll").className).toContain(
      "overflow-x-auto",
    );
    expect(screen.getByTestId("top-menu-links-scroll").className).toContain(
      "overflow-y-hidden",
    );
    expect(screen.getByTestId("top-menu-links-scroll").className).toContain(
      "md:basis-auto",
    );
    expect(screen.getByRole("link", { name: "Bardo" }).className).toContain(
      "md:hidden",
    );
    expect(
      screen.getByTestId("experimental-dropdown-desktop").className,
    ).toContain("hidden");
    expect(
      screen.getByRole("link", { name: "Observatory" }).className,
    ).toContain("overflow-hidden");
    expect(screen.getByText("Observatory").className).toContain("truncate");
    expect(screen.getByTestId("user-dropdown-trigger").className).toContain(
      "truncate",
    );
  });

  it("does not render team-only navigation for external users", () => {
    renderTopMenu({
      isSoftmaxTeamMember: false,
      isSoftmaxAdmin: false,
    });

    expect(screen.queryByRole("link", { name: "Universe" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Bardo" })).toBeNull();
    expect(screen.queryByTestId("experimental-dropdown-desktop")).toBeNull();
  });
});
