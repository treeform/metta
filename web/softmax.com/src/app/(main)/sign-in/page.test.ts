import { beforeEach, describe, expect, it, vi } from "vitest";

const redirect = vi.fn();
const auth = vi.fn();
const isLocalDashboardSessionEnabled = vi.fn();

vi.mock("next/navigation", () => ({
  redirect,
}));

vi.mock("@/lib/auth", () => ({
  auth,
}));

vi.mock("@/lib/localDashboardSession", () => ({
  isLocalDashboardSessionEnabled,
}));

describe("/sign-in", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.resetModules();
    isLocalDashboardSessionEnabled.mockReturnValue(false);
  });

  it("redirects authenticated users to the requested redirect_url", async () => {
    auth.mockResolvedValue({ user: { id: "user-123" } });
    const { default: SignInPage } = await import("./page");

    await SignInPage({
      searchParams: Promise.resolve({ redirect_url: "/observatory/home" }),
    });

    expect(redirect).toHaveBeenCalledWith("/observatory/home");
  });

  it("falls back to /observatory for invalid redirect_url values", async () => {
    auth.mockResolvedValue({ user: { id: "user-123" } });
    const { default: SignInPage } = await import("./page");

    await SignInPage({
      searchParams: Promise.resolve({ redirect_url: "https://evil.example" }),
    });

    expect(redirect).toHaveBeenCalledWith("/observatory");
  });

  it("rejects redirect_url values containing backslashes", async () => {
    auth.mockResolvedValue({ user: { id: "user-123" } });
    const { default: SignInPage } = await import("./page");

    await SignInPage({
      searchParams: Promise.resolve({ redirect_url: "/\\evil.com" }),
    });

    expect(redirect).toHaveBeenCalledWith("/observatory");
  });

  it("shows the local dashboard session button in local development", async () => {
    auth.mockResolvedValue(null);
    isLocalDashboardSessionEnabled.mockReturnValue(true);
    const { default: SignInPage } = await import("./page");

    const page = await SignInPage({
      searchParams: Promise.resolve({ redirect_url: "/observatory/home" }),
    });

    expect(JSON.stringify(page)).toContain("Continue locally");
    expect(JSON.stringify(page)).toContain("/api/dev/sign-in");
  });
});
