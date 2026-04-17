import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const loadUserByMachineTokenMock = vi.fn();
const fetchObservatoryWhoAmIMock = vi.fn();

vi.mock("@/lib/user", () => ({
  loadUserByMachineToken: loadUserByMachineTokenMock,
  fetchObservatoryWhoAmI: fetchObservatoryWhoAmIMock,
}));

describe("/api/whoami", () => {
  beforeEach(() => {
    loadUserByMachineTokenMock.mockReset();
    fetchObservatoryWhoAmIMock.mockReset();
  });

  it("returns a compatibility whoami payload for legacy machine tokens", async () => {
    loadUserByMachineTokenMock.mockResolvedValue({
      id: "u_legacy",
      email: "legacy@example.com",
      name: "Legacy User",
      discordId: null,
      isSoftmaxTeamMember: true,
      createdAt: "2026-01-01T00:00:00.000Z",
    });

    const { GET } = await import("./route");
    const response = await GET(
      new NextRequest("https://softmax.com/api/whoami", {
        headers: { Authorization: "Bearer legacy-token" },
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      user_email: "legacy@example.com",
      is_softmax_team_member: true,
      is_softmax_admin: false,
      subject_type: "user",
      subject_id: "u_legacy",
      owner_user_id: "u_legacy",
      scopes: [],
    });
    expect(fetchObservatoryWhoAmIMock).not.toHaveBeenCalled();
  });

  it("falls back to Observatory whoami for Observatory credentials", async () => {
    loadUserByMachineTokenMock.mockResolvedValue(null);
    fetchObservatoryWhoAmIMock.mockResolvedValue({
      user_email: "user@example.com",
      is_softmax_team_member: false,
      is_softmax_admin: false,
      subject_type: "player",
      subject_id: "ply_123",
      owner_user_id: "u_123",
      scopes: [],
    });

    const { GET } = await import("./route");
    const response = await GET(
      new NextRequest("https://softmax.com/api/whoami", {
        headers: { "X-Auth-Token": "ply_testtoken" },
      }),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      user_email: "user@example.com",
      is_softmax_team_member: false,
      is_softmax_admin: false,
      subject_type: "player",
      subject_id: "ply_123",
      owner_user_id: "u_123",
      scopes: [],
    });
  });

  it("returns 401 for invalid credentials", async () => {
    loadUserByMachineTokenMock.mockResolvedValue(null);
    fetchObservatoryWhoAmIMock.mockResolvedValue(null);

    const { GET } = await import("./route");
    const response = await GET(
      new NextRequest("https://softmax.com/api/whoami", {
        headers: { Authorization: "Bearer bad-token" },
      }),
    );

    expect(response.status).toBe(401);
    await expect(response.json()).resolves.toEqual({
      error: "Invalid or expired token",
    });
  });
});
