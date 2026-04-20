import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadUserByMachineTokenMock = vi.fn();
const loadUserByObservatoryCredentialMock = vi.fn();

vi.mock("@/lib/user", () => ({
  loadUserByMachineToken: loadUserByMachineTokenMock,
  loadUserByObservatoryCredential: loadUserByObservatoryCredentialMock,
}));

describe("/api/validate", () => {
  beforeEach(() => {
    loadUserByMachineTokenMock.mockReset();
    loadUserByObservatoryCredentialMock.mockReset();
  });

  it("falls back to Observatory credentials when no machine token matches", async () => {
    loadUserByMachineTokenMock.mockResolvedValue(null);
    loadUserByObservatoryCredentialMock.mockResolvedValue({
      id: "u_123",
      email: "user@example.com",
      name: "User",
      discordId: null,
      isSoftmaxTeamMember: false,
      createdAt: "2026-01-01T00:00:00.000Z",
    });

    const { GET } = await import("./route");
    const response = await GET(
      new NextRequest("https://softmax.com/api/validate", {
        headers: { Authorization: "Bearer usr_testtoken" },
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      valid: true,
      user: {
        id: "u_123",
        email: "user@example.com",
        name: "User",
        discordId: null,
        isSoftmaxTeamMember: false,
        createdAt: "2026-01-01T00:00:00.000Z",
      },
    });
    expect(loadUserByMachineTokenMock).toHaveBeenCalledWith("usr_testtoken");
    expect(loadUserByObservatoryCredentialMock).toHaveBeenCalledWith(
      "usr_testtoken",
      { fromValidateRoute: true },
    );
  });

  it("returns 401 for invalid tokens", async () => {
    loadUserByMachineTokenMock.mockResolvedValue(null);
    loadUserByObservatoryCredentialMock.mockResolvedValue(null);

    const { GET } = await import("./route");
    const response = await GET(
      new NextRequest("https://softmax.com/api/validate", {
        headers: { "X-Auth-Token": "bad-token" },
      }),
    );

    expect(response.status).toBe(401);
    await expect(response.json()).resolves.toEqual({
      valid: false,
      error: "Invalid or expired token",
    });
  });
});
