import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const auth = vi.fn();
const findUnique = vi.fn();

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

describe("observatory proxy auth gate", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.resetModules();
  });

  it("redirects unauthenticated requests to sign-in with redirect_url", async () => {
    auth.mockImplementation(
      (handler: (request: NextRequest) => Promise<Response>) => {
        return (request: NextRequest) =>
          handler(Object.assign(request, { auth: null }));
      },
    );
    const { default: proxy } = await import("./proxy");

    const response = await proxy(
      new NextRequest("https://softmax.com/observatory/home?tab=overview"),
      {} as never,
    );
    expect(response).toBeInstanceOf(Response);

    expect(response!.status).toBe(307);
    expect(response!.headers.get("location")).toBe(
      "https://softmax.com/sign-in?redirect_url=%2Fobservatory%2Fhome%3Ftab%3Doverview",
    );
  });

  it("redirects incomplete users to complete-profile with redirect_url", async () => {
    auth.mockImplementation(
      (handler: (request: NextRequest) => Promise<Response>) => {
        return (request: NextRequest) =>
          handler(
            Object.assign(request, { auth: { user: { id: "user-123" } } }),
          );
      },
    );
    findUnique.mockResolvedValue({
      profileCompleted: false,
      tosVersion: "2026-02-v1",
    });
    const { default: proxy } = await import("./proxy");

    const response = await proxy(
      new NextRequest("https://softmax.com/observatory/home?tab=overview"),
      {} as never,
    );
    expect(response).toBeInstanceOf(Response);

    expect(response!.status).toBe(307);
    expect(response!.headers.get("location")).toBe(
      "https://softmax.com/complete-profile?redirect_url=%2Fobservatory%2Fhome%3Ftab%3Doverview",
    );
  });

  it("redirects missing db users to sign-in with redirect_url", async () => {
    auth.mockImplementation(
      (handler: (request: NextRequest) => Promise<Response>) => {
        return (request: NextRequest) =>
          handler(
            Object.assign(request, { auth: { user: { id: "user-123" } } }),
          );
      },
    );
    findUnique.mockResolvedValue(null);
    const { default: proxy } = await import("./proxy");

    const response = await proxy(
      new NextRequest("https://softmax.com/observatory/home?tab=overview"),
      {} as never,
    );
    expect(response).toBeInstanceOf(Response);

    expect(response!.status).toBe(307);
    expect(response!.headers.get("location")).toBe(
      "https://softmax.com/sign-in?redirect_url=%2Fobservatory%2Fhome%3Ftab%3Doverview",
    );
  });

  it("protects the private play.md prompt while leaving public play.md static", async () => {
    auth.mockImplementation(
      (handler: (request: NextRequest) => Promise<Response>) => {
        return (request: NextRequest) =>
          handler(Object.assign(request, { auth: null }));
      },
    );
    const { config, default: proxy } = await import("./proxy");

    expect(config.matcher).toContain("/private_play.md");
    expect(config.matcher).not.toContain("/play.md");

    const response = await proxy(
      new NextRequest("https://softmax.com/private_play.md"),
      {} as never,
    );
    expect(response).toBeInstanceOf(Response);

    expect(response!.status).toBe(307);
    expect(response!.headers.get("location")).toBe(
      "https://softmax.com/sign-in?redirect_url=%2Fprivate_play.md",
    );
  });
});
