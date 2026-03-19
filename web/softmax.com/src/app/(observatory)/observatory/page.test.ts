import { beforeEach, describe, expect, it, vi } from "vitest";

const redirect = vi.fn();
const auth = vi.fn();
const loadUserById = vi.fn();
const getActAsExternal = vi.fn();

vi.mock("next/navigation", () => ({
  redirect,
}));

vi.mock("@/lib/auth", () => ({
  auth,
}));

vi.mock("@/lib/user", () => ({
  loadUserById,
}));

vi.mock("@/observatory/auth/server", () => ({
  getActAsExternal,
}));

describe("/observatory", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.resetModules();
  });

  it("redirects Softmax users to Universe", async () => {
    auth.mockResolvedValue({ user: { id: "user-1" } });
    loadUserById.mockResolvedValue({ isSoftmaxTeamMember: true });
    getActAsExternal.mockResolvedValue(false);

    const { default: ObservatoryHomePage } = await import("./page");

    await ObservatoryHomePage();

    expect(redirect).toHaveBeenCalledWith("/observatory/universe");
  });

  it("redirects external users to Policies", async () => {
    auth.mockResolvedValue({ user: { id: "user-1" } });
    loadUserById.mockResolvedValue({ isSoftmaxTeamMember: true });
    getActAsExternal.mockResolvedValue(true);

    const { default: ObservatoryHomePage } = await import("./page");

    await ObservatoryHomePage();

    expect(redirect).toHaveBeenCalledWith("/observatory/policies");
  });
});
