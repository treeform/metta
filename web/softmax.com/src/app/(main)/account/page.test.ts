import { beforeEach, describe, expect, it, vi } from "vitest";

const redirect = vi.fn();

vi.mock("next/navigation", () => ({
  redirect,
}));

describe("/account", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.resetModules();
  });

  it("redirects to the observatory account page", async () => {
    const { default: AccountPage } = await import("./page");

    await AccountPage();

    expect(redirect).toHaveBeenCalledWith("/observatory/account");
  });
});
