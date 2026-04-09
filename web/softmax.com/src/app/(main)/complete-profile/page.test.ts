import { beforeEach, describe, expect, it, vi } from "vitest";

const REDIRECT_ERROR = new Error("NEXT_REDIRECT");
const redirect = vi.fn();
const auth = vi.fn();
const findUnique = vi.fn();

vi.mock("next/navigation", () => ({
  redirect,
}));

vi.mock("@/lib/auth", () => ({
  auth,
}));

vi.mock("@/lib/db/prisma", () => ({
  prisma: {
    user: {
      findUnique,
    },
  },
}));

describe("/complete-profile", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.resetModules();
    redirect.mockImplementation(() => {
      throw REDIRECT_ERROR;
    });
  });

  it("redirects unauthenticated users to sign-in with redirect_url preserved", async () => {
    auth.mockResolvedValue(null);
    const { default: CompleteProfilePage } = await import("./page");

    await expect(
      CompleteProfilePage({
        searchParams: Promise.resolve({ redirect_url: "/observatory/home" }),
      }),
    ).rejects.toThrow(REDIRECT_ERROR);

    expect(redirect).toHaveBeenCalledWith(
      "/sign-in?redirect_url=%2Fobservatory%2Fhome",
    );
  });

  it("redirects complete profiles to the requested redirect_url", async () => {
    auth.mockResolvedValue({ user: { id: "user-123" } });
    findUnique.mockResolvedValue({
      name: "Test User",
      email: "test@example.com",
      institution: "Softmax",
      profileCompleted: true,
      tosVersion: "2026-02-v1",
      consentServiceUpdates: false,
      consentMarketing: false,
    });
    const { default: CompleteProfilePage } = await import("./page");

    await expect(
      CompleteProfilePage({
        searchParams: Promise.resolve({ redirect_url: "/observatory/home" }),
      }),
    ).rejects.toThrow(REDIRECT_ERROR);

    expect(redirect).toHaveBeenCalledWith("/observatory/home");
  });

  it("redirects missing db users back to sign-in with redirect_url preserved", async () => {
    auth.mockResolvedValue({ user: { id: "user-123" } });
    findUnique.mockResolvedValue(null);
    const { default: CompleteProfilePage } = await import("./page");

    await expect(
      CompleteProfilePage({
        searchParams: Promise.resolve({ redirect_url: "/observatory/home" }),
      }),
    ).rejects.toThrow(REDIRECT_ERROR);

    expect(redirect).toHaveBeenCalledWith(
      "/sign-in?redirect_url=%2Fobservatory%2Fhome",
    );
  });
});
