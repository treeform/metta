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

  it("leaves play markdown pages public", async () => {
    const { config } = await import("./proxy");

    expect(config.matcher).toEqual(["/observatory/:path*"]);
  });

  it("leaves public Coworld detail pages public", async () => {
    auth.mockImplementation(
      (handler: (request: NextRequest) => Promise<Response>) => {
        return (request: NextRequest) =>
          handler(Object.assign(request, { auth: null }));
      },
    );
    const { default: proxy } = await import("./proxy");

    const response = await proxy(
      new NextRequest("https://softmax.com/observatory/v2/coworlds/cow_123"),
      {} as never,
    );

    expect(response!.status).toBe(200);
    expect(response!.headers.get("location")).toBeNull();
    expect(findUnique).not.toHaveBeenCalled();
  });

  it("leaves public Coworld play join pages public", async () => {
    auth.mockImplementation(
      (handler: (request: NextRequest) => Promise<Response>) => {
        return (request: NextRequest) =>
          handler(Object.assign(request, { auth: null }));
      },
    );
    const { default: proxy } = await import("./proxy");

    const response = await proxy(
      new NextRequest(
        "https://softmax.com/observatory/v2/coworld-play/ps_123/join",
      ),
      {} as never,
    );

    expect(response!.status).toBe(200);
    expect(response!.headers.get("location")).toBeNull();
    expect(findUnique).not.toHaveBeenCalled();
  });
});
