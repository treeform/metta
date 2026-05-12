import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

import {
  getLocalDashboardUserSeed,
  isLocalDashboardSessionEnabled,
} from "./localDashboardSession";

describe("local dashboard sessions", () => {
  beforeEach(() => {
    vi.unstubAllEnvs();
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("OBSERVATORY_API_URL", "http://127.0.0.1:8000");
  });

  it("is enabled for local development URLs", async () => {
    vi.stubEnv("SITE_URL", "http://localhost:3002");

    expect(isLocalDashboardSessionEnabled()).toBe(true);
  });

  it("is disabled outside local development URLs", async () => {
    vi.stubEnv("SITE_URL", "https://preview.example.com");

    expect(isLocalDashboardSessionEnabled()).toBe(false);
  });

  it("is disabled when the Observatory API is not local", async () => {
    vi.stubEnv("SITE_URL", "http://localhost:3002");
    vi.stubEnv(
      "OBSERVATORY_API_URL",
      "https://api.observatory.softmax-research.net",
    );

    expect(isLocalDashboardSessionEnabled()).toBe(false);
  });

  it("uses explicit local dashboard user settings", async () => {
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_USER_ID", "user-1");
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_USER_EMAIL", "user@example.com");
    vi.stubEnv("SOFTMAX_LOCAL_DASHBOARD_USER_NAME", "User One");

    expect(getLocalDashboardUserSeed()).toEqual({
      id: "user-1",
      email: "user@example.com",
      name: "User One",
    });
  });
});
