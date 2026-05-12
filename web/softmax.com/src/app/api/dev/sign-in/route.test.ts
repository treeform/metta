import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

vi.mock("server-only", () => ({}));

const { userUpsert, sessionCreate } = vi.hoisted(() => ({
  userUpsert: vi.fn(),
  sessionCreate: vi.fn(),
}));

vi.mock("@/lib/db/prisma", () => ({
  prisma: {
    user: {
      upsert: userUpsert,
    },
    session: {
      create: sessionCreate,
    },
  },
}));

import { POST } from "./route";

function devSignInRequest(url: string, origin: string) {
  return new NextRequest(url, {
    method: "POST",
    headers: {
      origin,
      "content-type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({ redirect_url: "/observatory/home" }),
  });
}

describe("/api/dev/sign-in", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("SITE_URL", "http://localhost:3002");
    vi.stubEnv("NEXTAUTH_URL", "");
    vi.stubEnv("OBSERVATORY_API_URL", "http://127.0.0.1:8000");
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_SESSION", "");
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_USER_ID", "local-user");
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_USER_EMAIL", "local@example.com");
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_USER_NAME", "Local User");
    userUpsert.mockResolvedValue({ id: "local-user" });
    sessionCreate.mockResolvedValue({});
  });

  it("creates a normal dashboard session for trusted local requests", async () => {
    const response = await POST(
      devSignInRequest(
        "http://localhost:3002/api/dev/sign-in",
        "http://localhost:3002",
      ),
    );

    expect(response.status).toBe(303);
    expect(response.headers.get("location")).toBe(
      "http://localhost:3002/observatory/home",
    );
    expect(response.headers.get("set-cookie")).toContain(
      "authjs.session-token=",
    );
    expect(userUpsert).toHaveBeenCalledWith(
      expect.objectContaining({
        where: { id: "local-user" },
        create: expect.objectContaining({
          id: "local-user",
          email: "local@example.com",
          profileCompleted: true,
        }),
      }),
    );
    expect(sessionCreate).toHaveBeenCalledWith({
      data: {
        sessionToken: expect.any(String),
        userId: "local-user",
        expires: expect.any(Date),
      },
    });
  });

  it("does not create sessions for non-local requests", async () => {
    const response = await POST(
      devSignInRequest(
        "http://192.168.1.10:3002/api/dev/sign-in",
        "http://192.168.1.10:3002",
      ),
    );

    expect(response.status).toBe(404);
    expect(userUpsert).not.toHaveBeenCalled();
    expect(sessionCreate).not.toHaveBeenCalled();
  });

  it("does not create sessions for cross-site local requests", async () => {
    const response = await POST(
      devSignInRequest(
        "http://localhost:3002/api/dev/sign-in",
        "https://example.com",
      ),
    );

    expect(response.status).toBe(404);
    expect(userUpsert).not.toHaveBeenCalled();
    expect(sessionCreate).not.toHaveBeenCalled();
  });
});
