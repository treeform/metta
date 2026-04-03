import { beforeEach, describe, expect, it, vi } from "vitest";

const redirect = vi.fn();

vi.mock("next/navigation", () => ({
  redirect,
}));

describe("/observatory", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.resetModules();
  });

  it("always redirects to the observatory home route", async () => {
    const { default: ObservatoryHomePage } = await import("./page");

    await ObservatoryHomePage();

    expect(redirect).toHaveBeenCalledWith("/observatory/home");
  });
});
