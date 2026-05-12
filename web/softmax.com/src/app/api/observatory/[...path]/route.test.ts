import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

const getApiHeadersFromSessionMock = vi.fn();
const getObservatoryApiBaseUrlMock = vi.fn();

vi.mock("@/observatory/auth/server", () => ({
  getApiHeadersFromSession: getApiHeadersFromSessionMock,
}));

vi.mock("@/observatory/api-base-url", () => ({
  getObservatoryApiBaseUrl: getObservatoryApiBaseUrlMock,
}));

describe("/api/observatory proxy", () => {
  beforeEach(() => {
    getApiHeadersFromSessionMock.mockReset();
    getApiHeadersFromSessionMock.mockResolvedValue({
      "X-Auth-Token": "session-token",
    });
    getObservatoryApiBaseUrlMock.mockReset();
    getObservatoryApiBaseUrlMock.mockReturnValue("https://api.example.com");
    vi.unstubAllGlobals();
  });

  it("forwards multipart uploads as bytes", async () => {
    const fetchMock = vi.fn(async (_url: URL, _init: RequestInit) => {
      return Response.json({
        avatar_url: "https://cdn.example.com/avatar.png",
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const body = Uint8Array.from([0, 255, 216, 128, 65]);

    const { POST } = await import("./route");
    const response = await POST(
      new NextRequest(
        "https://softmax.com/api/observatory/v2/players/ply_1/avatar",
        {
          method: "POST",
          headers: { "Content-Type": "multipart/form-data; boundary=test" },
          body,
        },
      ),
      {
        params: Promise.resolve({ path: ["v2", "players", "ply_1", "avatar"] }),
      },
    );

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url.toString()).toBe(
      "https://api.example.com/v2/players/ply_1/avatar",
    );
    expect(init.headers).toMatchObject({
      "content-type": "multipart/form-data; boundary=test",
      "X-Auth-Token": "session-token",
    });
    expect(init.body).toBeInstanceOf(ArrayBuffer);
    expect(Array.from(new Uint8Array(init.body as ArrayBuffer))).toEqual(
      Array.from(body),
    );
  });
});
